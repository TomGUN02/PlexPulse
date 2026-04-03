import os
import sys
import time
import json
import socket
import threading
import logging
import requests
import subprocess

from plexapi.myplex import MyPlexAccount
from pypresence import Presence, ActivityType, StatusDisplayType

from paths import resource_dir

# ──────────────────────────────────────────────
CONFIG_PATH = os.path.expanduser("~/.config/PlexPulse/config.json")
SOCKET_PATH = "/tmp/plexpulse.sock"
ICON_PATH = os.path.join(resource_dir(), "assets", "icon.png")

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# ──────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────

def config_exists() -> bool:
    return os.path.exists(CONFIG_PATH)

def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return json.load(f)

def reset_config():
    try:
        os.remove(CONFIG_PATH)
        logging.info("Config reset.")
    except Exception as e:
        logging.error(f"Could not reset config: {e}")

# ──────────────────────────────────────────────
# LITTERBOX
# ──────────────────────────────────────────────

def upload_to_litterbox(image_data: bytes) -> str | None:
    """Upload image bytes to Litterbox (no API key required) and return public URL."""
    try:
        response = requests.post(
            "https://litterbox.catbox.moe/resources/internals/api.php",
            data={"reqtype": "fileupload", "time": "24h"},
            files={"fileToUpload": ("cover.jpg", image_data, "image/jpeg")},
            timeout=10
        )
        if response.status_code == 200 and response.text.startswith("https://"):
            return response.text.strip()
    except Exception as e:
        logging.warning(f"Litterbox upload failed: {e}")
    return None

# ──────────────────────────────────────────────
# CLI CLIENT
# ──────────────────────────────────────────────

def send_command(cmd: str) -> str:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.connect(SOCKET_PATH)
            s.sendall(cmd.encode())
            return s.recv(1024).decode().strip()
    except FileNotFoundError:
        return "Error: PlexPulse is not running."
    except Exception as e:
        return f"Error: {e}"

# ──────────────────────────────────────────────
# MAIN CLASS
# ──────────────────────────────────────────────

class PlexPresence:

    def __init__(self):
        self.running  = True
        self.rpc      = None
        self.plex_servers = []
        self.config   = load_config()
        # Official PlexPulse Discord application (Rich Presence assets).
        self.discord_client_id = "311286157298237440"
        self.paused   = False
        self.status   = "idle"  # idle | playing | paused | error | privacy

        # Cache: thumb path -> (litterbox URL, timestamp)
        self._poster_cache: dict[str, tuple[str, float]] = {}
        self._cache_ttl: float = 3600  # 1 hour

        # Rich Presence: bust Discord cache when the playing item changes
        self._last_presence_sig: str | None = None
        self._current_presence_sig: str | None = None

        # (id(plex_server), sessionKey) -> last viewOffset (ms); spot sessions that never progress
        self._session_offsets: dict[tuple[int, int], int] = {}

    # ── SOCKET SERVER ──────────────────────────

    def start_socket_server(self):
        if os.path.exists(SOCKET_PATH):
            os.remove(SOCKET_PATH)

        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(SOCKET_PATH)
        server.listen(5)
        server.settimeout(1)
        logging.info(f"Socket server listening on {SOCKET_PATH}")

        while self.running:
            try:
                conn, _ = server.accept()
                threading.Thread(target=self._handle_command, args=(conn,), daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    logging.error(f"Socket error: {e}")

        server.close()
        if os.path.exists(SOCKET_PATH):
            os.remove(SOCKET_PATH)

    def _handle_command(self, conn):
        try:
            cmd = conn.recv(1024).decode().strip()
            response = self._execute_command(cmd)
            conn.sendall(response.encode())
        except Exception as e:
            logging.warning(f"Command error: {e}")
        finally:
            conn.close()

    def _execute_command(self, cmd: str) -> str:
        if cmd == "pause":
            self.paused = not self.paused
            if self.paused:
                self.status = "privacy"
                if self.rpc:
                    try:
                        self.rpc.clear()
                    except Exception:
                        pass
                return "Privacy mode ON"
            return "Privacy mode OFF"

        elif cmd == "reconnect":
            self.plex_servers = []
            if self.rpc:
                try:
                    self.rpc.close()
                except Exception:
                    pass
            self.rpc = None
            return "Reconnecting..."

        elif cmd == "reset":
            reset_config()
            self.running = False
            return "Config reset. Stopping daemon..."

        elif cmd == "status":
            return {
                "playing": "🟢 Playing",
                "paused":  "🔵 Paused",
                "idle":    "🟠 Idle",
                "error":   "🔴 Error",
                "privacy": "⚪ Privacy mode",
            }.get(self.status, "Unknown")

        elif cmd == "stop":
            self.running = False
            return "Stopping..."

        return f"Unknown command: {cmd}"

    # ── PLEX ───────────────────────────────────

    def connect_plex(self):
        try:
            logging.info("Connecting to Plex...")
            account = MyPlexAccount(token=self.config['auth_token'])
            self.plex_servers = []

            server_filter = self.config.get("server_filter", [])  # [] = all

            for r in account.resources():
                if r.product != "Plex Media Server":
                    continue
                if server_filter and r.name not in server_filter:
                    continue
                try:
                    plex = r.connect(timeout=5)
                    self.plex_servers.append(plex)
                    logging.info(f"Connected: {r.name}")
                except Exception as e:
                    if any(x in str(e) for x in ["172.", "plex.direct", "timeout", "8443"]):
                        logging.debug(f"Skipping unreachable address for {r.name}: {e}")
                        continue
                    logging.error(f"Could not connect to {r.name}: {e}")

        except Exception as e:
            self.status = "error"
            logging.error(f"Plex connection error: {e}")

    # ── DISCORD ────────────────────────────────

    def connect_discord(self):
        try:
            base = f"/run/user/{os.getuid()}/"
            for i in range(10):
                if os.path.exists(f"{base}discord-ipc-{i}"):
                    self.rpc = Presence(self.discord_client_id, pipe=i)
                    self.rpc.connect()
                    logging.info("Discord connected")
                    return
            logging.warning("No Discord IPC pipe found. Is Discord running?")
        except Exception as e:
            self.status = "error"
            logging.error(f"Discord RPC error: {e}")
            self.rpc = None

    # ── POSTER ─────────────────────────────────

    def get_poster_url(self, thumb: str | None, plex=None) -> str:
        if not thumb:
            return "plex_logo"

        if thumb in self._poster_cache:
            url, uploaded_at = self._poster_cache[thumb]
            if time.time() - uploaded_at < self._cache_ttl:
                return url
            del self._poster_cache[thumb]
            logging.debug(f"Poster cache expired for {thumb}")

        try:
            if plex is None:
                plex = self.plex_servers[0]
            response = requests.get(
                f"{plex._baseurl}{thumb}",
                headers={"X-Plex-Token": plex._token},
                timeout=10
            )
            response.raise_for_status()
            url = upload_to_litterbox(response.content)
            if url:
                self._poster_cache[thumb] = (url, time.time())
                logging.info(f"Poster uploaded: {url}")
                return url
        except Exception as e:
            logging.warning(f"Could not fetch/upload poster: {e}")

        return "plex_logo"

    @staticmethod
    def _dedupe_sessions_by_rating(sessions: list) -> list:
        """If the same title is reported twice (multi-device), keep the newest Plex session."""
        best: dict[int | str, tuple] = {}
        for s, plex in sessions:
            rk = getattr(s, "ratingKey", None)
            if rk is None:
                rk = f"id:{id(s)}"
            sk = getattr(s, "sessionKey", 0) or 0
            prev = best.get(rk)
            if prev is None or sk >= (getattr(prev[0], "sessionKey", 0) or 0):
                best[rk] = (s, plex)
        return list(best.values())

    # ── ACTIVITY ───────────────────────────────

    def get_activity(self):
        self._current_presence_sig = None
        sessions = []
        for plex in self.plex_servers:
            try:
                for s in plex.sessions():
                    sessions.append((s, plex))
            except Exception as e:
                logging.warning(f"Could not fetch sessions: {e}")

        if not sessions:
            return None

        user_filter = (self.config.get("user_filter") or "").strip()
        user = user_filter.lower()
        filtered = []
        for s, plex in sessions:
            try:
                usernames = getattr(s, "usernames", [])
                if not usernames:
                    # Only include unidentified sessions in "all users" mode; otherwise we cannot
                    # tell whose playback it is and would leak other users when we're idle.
                    if not user_filter:
                        filtered.append((s, plex))
                    continue
                if not user_filter or any(user in u.lower() for u in usernames):
                    filtered.append((s, plex))
            except Exception:
                pass

        if user_filter:
            sessions = filtered
        else:
            sessions = filtered if filtered else sessions

        active_sessions = []
        for s, plex in sessions:
            try:
                if hasattr(s, "players") and s.players:
                    if s.players[0].state == "playing":
                        active_sessions.append((s, plex))
                else:
                    active_sessions.append((s, plex))
            except Exception:
                pass

        if not active_sessions:
            return None

        active_sessions = self._dedupe_sessions_by_rating(active_sessions)
        if not active_sessions:
            return None

        # Prefer sessions whose viewOffset actually advances between polls. Plex often keeps old
        # clients as state=playing even when nothing is really moving (ghost tab / stuck player).
        priority = self.config.get("media_priority", "music_first")
        now_keys: set[tuple[int, int]] = set()
        scored: list[tuple[int, int, int, object, object]] = []

        for s, plex in active_sessions:
            plex_id = id(plex)
            sk = int(getattr(s, "sessionKey", 0) or 0)
            key = (plex_id, sk)
            now_keys.add(key)
            vo = int(getattr(s, "viewOffset", 0) or 0)
            prev_vo = self._session_offsets.get(key)
            self._session_offsets[key] = vo

            if prev_vo is None:
                liveness = 1
            else:
                delta = vo - prev_vo
                if delta >= 500:
                    liveness = 3
                elif delta > 0:
                    liveness = 2
                else:
                    liveness = 0

            if priority == "music_first":
                type_rank = 0 if s.type == "track" else 1
            else:
                type_rank = 0

            scored.append((liveness, type_rank, -sk, s, plex))

        for k in list(self._session_offsets.keys()):
            if k not in now_keys:
                del self._session_offsets[k]

        scored.sort(key=lambda t: (-t[0], t[1], t[2]))
        current, current_plex = scored[0][3], scored[0][4]
        rk = getattr(current, "ratingKey", None)
        # Include title/artist so Discord clears when the track changes (Plex can reuse ratingKey in edge cases).
        t = (getattr(current, "title", None) or "")[:120]
        gp = (getattr(current, "grandparentTitle", None) or "")[:120]
        self._current_presence_sig = f"{rk}|{current.type}|{t}|{gp}"

        now = int(time.time())
        start = end = None
        try:
            if hasattr(current, "viewOffset") and hasattr(current, "duration"):
                position = current.viewOffset / 1000
                duration = current.duration / 1000
                start = int(now - position)
                end   = int(start + duration)
                if hasattr(current, "players") and current.players:
                    if current.players[0].state == "paused":
                        self.status = "paused"
                        start = end = None
                    else:
                        self.status = "playing"
        except Exception:
            pass

        # LISTENING → Discord: "Listening to <name>". Use name "Plexamp" to match Plexamp branding.
        # details = track (bold), state = artist / album (RPC has no third line for extra fields).
        if current.type == "track":
            cover = self.get_poster_url(getattr(current, "parentThumb", None), current_plex)
            artist = current.grandparentTitle or "Unknown Artist"
            album = getattr(current, "parentTitle", "") or ""
            track = current.title or "Unknown Track"
            state_lines = f"by {artist}"
            if album:
                state_lines += f"\non {album}"
            return {
                "name": "Plexamp",
                "details": track,
                "state": state_lines,
                "status_display_type": StatusDisplayType.DETAILS,
                "large_image": cover,
                "large_text": track,
                "small_text": "🎧 Plexamp",
                "start": start,
                "end": end,
                "activity_type": ActivityType.LISTENING,
            }

        # WATCHING → Discord: "Watching <name>". name "Plex" gives header "Watching Plex"; title stays in details.
        if current.type == "episode":
            cover = self.get_poster_url(getattr(current, "grandparentThumb", None), current_plex)
            series = current.grandparentTitle or "Unknown"
            ep_title = current.title or "Episode"
            si = int(getattr(current, "parentIndex", 0) or 0)
            ei = int(getattr(current, "index", 0) or 0)
            ep_line = f"S{si:02d}E{ei:02d} - {ep_title}"
            if len(ep_line) > 128:
                ep_line = ep_line[:125] + "..."
            return {
                "name": "Plex",
                "details": series,
                "state": ep_line,
                "status_display_type": StatusDisplayType.DETAILS,
                "large_image": cover,
                "large_text": series,
                "small_text": "📺 Watching",
                "start": start, "end": end,
                "activity_type": ActivityType.WATCHING,
            }

        # MOVIE — same header "Watching Plex"; details = film title; state like reference cards
        cover = self.get_poster_url(getattr(current, "thumb", None), current_plex)
        title = current.title or "Unknown"
        return {
            "name": "Plex",
            "details": title,
            "state": "Playing",
            "status_display_type": StatusDisplayType.DETAILS,
            "large_image": cover,
            "large_text": title,
            "small_text": "🎬 Movie",
            "start": start, "end": end,
            "activity_type": ActivityType.WATCHING,
        }

    # ── LOOP ───────────────────────────────────

    def loop(self):
        while self.running:
            if not self.plex_servers:
                self.connect_plex()
            if not self.rpc:
                self.connect_discord()

            if not self.paused:
                activity = self.get_activity()
                if activity and self.rpc:
                    sig = self._current_presence_sig
                    if (
                        sig is not None
                        and self._last_presence_sig is not None
                        and sig != self._last_presence_sig
                    ):
                        try:
                            self.rpc.clear()
                        except Exception:
                            pass
                    self._last_presence_sig = sig
                    try:
                        self.rpc.update(**activity)
                    except Exception as e:
                        logging.warning(f"Discord update failed: {e}")
                        self.rpc = None
                elif self.rpc:
                    self._last_presence_sig = None
                    self.status = "idle"
                    try:
                        self.rpc.clear()
                    except Exception:
                        pass

            time.sleep(5)

    # ── TRAY ───────────────────────────────────

    def run_tray(self):
        """Qt system tray."""
        try:
            from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
            from PySide6.QtGui import QIcon, QAction
            from PySide6.QtCore import QTimer

            app = QApplication.instance() or QApplication(sys.argv)
            app.setQuitOnLastWindowClosed(False)

            tray = QSystemTrayIcon()
            tray.setIcon(QIcon(ICON_PATH))
            tray.setToolTip("PlexPulse")

            menu = QMenu()

            status_action = QAction("⚪ Loading...")
            status_action.setEnabled(False)
            menu.addAction(status_action)
            menu.addSeparator()

            pause_action = QAction("⏸  Pause presence")
            def toggle_pause():
                result = self._execute_command("pause")
                if "ON" in result:
                    tray.showMessage("PlexPulse", "Presence paused", QSystemTrayIcon.Information, 2000)
                else:
                    tray.showMessage("PlexPulse", "Presence resumed", QSystemTrayIcon.Information, 2000)
            pause_action.triggered.connect(toggle_pause)
            menu.addAction(pause_action)

            reconnect_action = QAction("🔄  Reconnect")
            reconnect_action.triggered.connect(
                lambda: (self._execute_command("reconnect"),
                         tray.showMessage("PlexPulse", "Reconnecting...", QSystemTrayIcon.Information, 2000))
            )
            menu.addAction(reconnect_action)

            setup_action = QAction("⚙  Setup")
            def open_setup():
                from setup_wizard import run_setup
                def on_complete():
                    self.config = load_config()
                    self._execute_command("reconnect")
                    tray.showMessage("PlexPulse", "Setup complete! Reconnecting...", QSystemTrayIcon.Information, 3000)
                run_setup(restart_callback=on_complete)
            setup_action.triggered.connect(open_setup)
            menu.addAction(setup_action)

            reset_action = QAction("🗑  Reset config")

            def reset_and_restart():
                # reset + stop daemon
                self._execute_command("reset")

                # Restart the process cleanly
                subprocess.Popen([sys.executable] + sys.argv)

                # Exit this instance
                app.quit()

            reset_action.triggered.connect(reset_and_restart)
            menu.addAction(reset_action)

            menu.addSeparator()

            quit_action = QAction("✖  Quit")
            quit_action.triggered.connect(
                lambda: (self._execute_command("stop"), app.quit())
            )
            menu.addAction(quit_action)

            tray.setContextMenu(menu)
            tray.show()

            # Update status label every 2s
            def update_status():
                labels = {
                    "playing": "🟢 Playing",
                    "paused":  "🔵 Paused",
                    "idle":    "🟠 Idle",
                    "error":   "🔴 Error",
                    "privacy": "⚪ Privacy mode",
                }
                label = labels.get(self.status, "Unknown")
                status_action.setText(label)
                tray.setToolTip(f"PlexPulse — {label}")
                pause_action.setText(
                    "▶  Resume presence" if self.paused else "⏸  Pause presence"
                )

            timer = QTimer()
            timer.timeout.connect(update_status)
            timer.start(2000)

            app.exec()

        except Exception as e:
            logging.error(f"Tray error: {e}")
            sys.exit(1)

    # ── RUN ────────────────────────────────────

    def run(self, with_tray: bool = True):
        threading.Thread(target=self.loop, daemon=True).start()
        threading.Thread(target=self.start_socket_server, daemon=True).start()

        if with_tray:
            self.run_tray()
        else:
            try:
                while self.running:
                    time.sleep(1)
            except KeyboardInterrupt:
                logging.info("Interrupted.")
            finally:
                self.running = False
                if self.rpc:
                    try:
                        self.rpc.close()
                    except Exception:
                        pass


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

COMMANDS = {"pause", "reconnect", "reset", "status", "stop"}

def print_help():
    prog = (
        os.path.basename(sys.executable)
        if getattr(sys, "frozen", False)
        else "python main.py"
    )
    print(f"""
PlexPulse — Plex Discord Rich Presence for Linux

Usage:
  {prog} [--notray]   Start the daemon (system tray by default; use --notray for headless)
  {prog} <command>    Send a command to a running daemon

Commands:
  status      Show current status
  pause       Toggle privacy mode (hide presence)
  reconnect   Force reconnection to Plex and Discord
  reset       Delete config file and stop the daemon
  stop        Stop the daemon
""")

if __name__ == "__main__":
    args = sys.argv[1:]
    # Tray is default; --notray runs headless. --tray is a no-op (for old .desktop / AppImage).
    with_tray = "--notray" not in args
    non_flag_args = [a for a in args if not a.startswith("--")]

    if "--help" in args or "-h" in args:
        print_help()
        sys.exit(0)

    # CLI command → send to running daemon
    if non_flag_args and non_flag_args[0] in COMMANDS:
        print(send_command(non_flag_args[0]))
        sys.exit(0)

    # No config → run setup wizard first
    if not config_exists():
        logging.info("No config found, launching setup wizard...")

        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication(sys.argv)

        from setup_wizard import run_setup
        if not run_setup():
            logging.error("Setup cancelled. Exiting.")
            sys.exit(1)

    PlexPresence().run(with_tray=with_tray)
