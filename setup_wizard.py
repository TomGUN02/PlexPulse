"""
PlexPulse Setup Wizard
Launched automatically on first run or via "Setup" in the tray menu.
Requires: PySide6, plexapi
"""

import os
import sys
import json
import html
import webbrowser
import time
import threading
import subprocess

from plexapi.myplex import MyPlexAccount, MyPlexPinLogin

from paths import resource_dir

CONFIG_PATH = os.path.expanduser("~/.config/PlexPulse/config.json")
ICON_PATH = os.path.join(resource_dir(), "assets", "icon.png")


def save_config(data: dict):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(data, f, indent=2)


def open_url_for_login(url: str) -> None:
    """
    Open OAuth URL on Linux: Qt uses the desktop portal/session (works better on
    Wayland than webbrowser alone); fall back to xdg-open and webbrowser.
    """
    try:
        from PySide6.QtGui import QGuiApplication, QDesktopServices
        from PySide6.QtCore import QUrl

        if QGuiApplication.instance() and QDesktopServices.openUrl(QUrl(url)):
            return
    except Exception:
        pass
    try:
        subprocess.Popen(
            ["xdg-open", url],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return
    except FileNotFoundError:
        pass
    except Exception:
        pass
    webbrowser.open(url)


def run_setup(restart_callback=None):
    """
    Launch the setup wizard.
    restart_callback: optional callable to restart the daemon after setup.
    """
    from PySide6.QtWidgets import (
        QApplication, QWizard, QWizardPage, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QListWidget, QListWidgetItem, QCheckBox,
        QButtonGroup, QRadioButton, QGroupBox, QSizePolicy, QProgressBar
    )
    from PySide6.QtGui import QIcon, QPixmap
    from PySide6.QtCore import Qt, QThread, Signal

    app = QApplication.instance()
    if app:
        app.setWindowIcon(QIcon(ICON_PATH))

    # ── Shared state between pages ──────────────────────────────────────
    state = {
        "account":    None,
        "auth_token": None,
        "servers":    [],      # list of PlexServer objects
        "users":      [],      # list of username strings
    }

    # ════════════════════════════════════════════════════════════════════
    # PAGE 1 — Plex Login
    # ════════════════════════════════════════════════════════════════════
    class LoginPage(QWizardPage):
        def __init__(self):
            super().__init__()
            self.setTitle("Connect to Plex")
            self.setSubTitle("Click the button below to open your browser and approve the connection.")
            self._done = False
            self._pin_login = None

            layout = QVBoxLayout()

            self.status_label = QLabel("Waiting for approval...")
            self.status_label.setAlignment(Qt.AlignCenter)
            self.status_label.hide()

            self.btn = QPushButton("🌐  Open Plex to Approve")
            self.btn.setFixedHeight(40)
            self.btn.clicked.connect(self._start_login)

            self.progress = QProgressBar()
            self.progress.setRange(0, 0)  # indeterminate
            self.progress.hide()

            self.link_label = QLabel()
            self.link_label.setWordWrap(True)
            self.link_label.setOpenExternalLinks(True)
            self.link_label.setTextFormat(Qt.TextFormat.RichText)
            self.link_label.setAlignment(Qt.AlignCenter)
            self.link_label.hide()

            layout.addStretch()
            layout.addWidget(self.btn)
            layout.addWidget(self.progress)
            layout.addWidget(self.status_label)
            layout.addWidget(self.link_label)
            layout.addStretch()
            self.setLayout(layout)

        def _start_login(self):
            self.btn.setEnabled(False)
            self.progress.show()
            self.status_label.show()
            self.status_label.setText("Waiting for approval in browser...")

            try:
                self._pin_login = MyPlexPinLogin(oauth=True)
                url = self._pin_login.oauthUrl()
                safe = html.escape(url, quote=True)
                self.link_label.setText(
                    f"If nothing opens, tap here:<br><a href=\"{safe}\">Open Plex sign-in</a>"
                )
                self.link_label.show()
                open_url_for_login(url)

            except Exception as e:
                self.link_label.hide()
                self.status_label.setText(f"❌ Failed to start login: {e}")
                self.btn.setEnabled(True)
                self.progress.hide()
                return

            threading.Thread(target=self._poll_login, daemon=True).start()

        def _poll_login(self):
            try:
                timeout = 300
                interval = 2
                elapsed = 0

                while elapsed < timeout:
                    self._pin_login.checkLogin()

                    if self._pin_login.token:
                        token = self._pin_login.token

                        state["auth_token"] = token
                        state["account"] = MyPlexAccount(token=token)

                        state["servers"] = [
                            r for r in state["account"].resources()
                            if r.product == "Plex Media Server"
                        ]

                        users = [state["account"].username]
                        try:
                            for u in state["account"].users():
                                users.append(u.username)
                        except Exception:
                            pass

                        state["users"] = users

                        self._set_status(f"✅ Logged in as {state['account'].username}", True)
                        return

                    time.sleep(interval)
                    elapsed += interval

                self._set_status("❌ Login timed out.", False)
                self.btn.setEnabled(True)

            except Exception as e:
                self._set_status(f"❌ Login error: {e}", False)
                self.btn.setEnabled(True)

        def _set_status(self, msg, success):
            self.status_label.setText(msg)
            self.progress.hide()
            self._done = success
            self.completeChanged.emit()

    # ════════════════════════════════════════════════════════════════════
    # PAGE 2 — Server Selection
    # ════════════════════════════════════════════════════════════════════
    class ServerPage(QWizardPage):
        def __init__(self):
            super().__init__()
            self.setTitle("Select Plex Server(s)")
            self.setSubTitle("Choose which servers to monitor. Select all to watch everything.")

            layout = QVBoxLayout()

            self.all_radio = QRadioButton("📡  All servers (recommended)")
            self.all_radio.setChecked(True)
            self.specific_radio = QRadioButton("🎯  Specific server(s):")

            self.list_widget = QListWidget()
            self.list_widget.setEnabled(False)

            self.all_radio.toggled.connect(lambda checked: self.list_widget.setEnabled(not checked))

            layout.addWidget(self.all_radio)
            layout.addWidget(self.specific_radio)
            layout.addWidget(self.list_widget)
            self.setLayout(layout)

        def initializePage(self):
            self.list_widget.clear()
            for r in state.get("servers", []):
                item = QListWidgetItem(f"🖥  {r.name}")
                item.setData(Qt.UserRole, r.name)
                item.setCheckState(Qt.Unchecked)
                self.list_widget.addItem(item)

        def get_selected_servers(self):
            if self.all_radio.isChecked():
                return []  # empty = all
            selected = []
            for i in range(self.list_widget.count()):
                item = self.list_widget.item(i)
                if item.checkState() == Qt.Checked:
                    selected.append(item.data(Qt.UserRole))
            return selected

    # ════════════════════════════════════════════════════════════════════
    # PAGE 3 — User Filter
    # ════════════════════════════════════════════════════════════════════
    class UserPage(QWizardPage):
        def __init__(self):
            super().__init__()
            self.setTitle("Select User Profile")
            self.setSubTitle(
                "For Discord, pick your own account. “All users” merges every playback on the server "
                "and often shows the wrong song."
            )

            layout = QVBoxLayout()

            self.specific_radio = QRadioButton("👤  This Plex account (recommended)")
            self.specific_radio.setChecked(True)
            self.all_radio = QRadioButton("👥  All users (shared server / advanced)")

            self.list_widget = QListWidget()
            self.list_widget.setSelectionMode(QListWidget.SingleSelection)
            self.list_widget.setEnabled(True)

            self.all_radio.toggled.connect(lambda checked: self.list_widget.setEnabled(not checked))

            layout.addWidget(self.specific_radio)
            layout.addWidget(self.all_radio)
            layout.addWidget(self.list_widget)
            self.setLayout(layout)

        def initializePage(self):
            self.list_widget.clear()
            for username in state.get("users", []):
                item = QListWidgetItem(f"👤  {username}")
                item.setData(Qt.UserRole, username)
                self.list_widget.addItem(item)
            if self.list_widget.count() > 0:
                self.list_widget.setCurrentRow(0)

        def isComplete(self):
            if self.all_radio.isChecked():
                return True
            return self.list_widget.currentRow() >= 0

        def get_user_filter(self):
            if self.all_radio.isChecked():
                return ""
            selected = self.list_widget.selectedItems()
            if selected:
                return selected[0].data(Qt.UserRole)
            acc = state.get("account")
            return acc.username if acc else ""

    # ════════════════════════════════════════════════════════════════════
    # PAGE 4 — Media Priority + Audiobook Libraries
    # ════════════════════════════════════════════════════════════════════
    class PreferencesPage(QWizardPage):
        def __init__(self):
            super().__init__()
            self.setTitle("Preferences")
            self.setSubTitle("Customize how PlexPulse behaves.")

            layout = QVBoxLayout()

            # Media priority
            priority_group = QGroupBox("Media Priority")
            priority_layout = QVBoxLayout()
            self.music_first = QRadioButton("🎵  Music first (recommended)")
            self.music_first.setChecked(True)
            self.first_active = QRadioButton("▶  First active session")
            priority_layout.addWidget(self.music_first)
            priority_layout.addWidget(self.first_active)
            priority_group.setLayout(priority_layout)

            # Audiobook libraries
            audiobook_group = QGroupBox("Audiobook Libraries (optional)")
            audiobook_layout = QVBoxLayout()
            note = QLabel("Check any libraries that contain audiobooks for better metadata.")
            note.setWordWrap(True)
            self.audiobook_list = QListWidget()
            audiobook_layout.addWidget(note)
            audiobook_layout.addWidget(self.audiobook_list)
            audiobook_group.setLayout(audiobook_layout)

            layout.addWidget(priority_group)
            layout.addWidget(audiobook_group)
            self.setLayout(layout)

        def initializePage(self):
            self.audiobook_list.clear()
            # Try to fetch libraries from all connected servers
            for r in state.get("servers", []):
                try:
                    plex = r.connect(timeout=5)
                    for lib in plex.library.sections():
                        if lib.type in ("artist", "show", "movie"):
                            continue  # skip obvious non-audiobook
                        item = QListWidgetItem(f"📚  [{r.name}] {lib.title}")
                        item.setData(Qt.UserRole, lib.title)
                        item.setCheckState(Qt.Unchecked)
                        self.audiobook_list.addItem(item)
                except Exception:
                    pass

        def get_priority(self):
            return "music_first" if self.music_first.isChecked() else "first_active"

        def get_audiobook_libraries(self):
            libs = []
            for i in range(self.audiobook_list.count()):
                item = self.audiobook_list.item(i)
                if item.checkState() == Qt.Checked:
                    libs.append(item.data(Qt.UserRole))
            return libs

    # ════════════════════════════════════════════════════════════════════
    # WIZARD
    # ════════════════════════════════════════════════════════════════════
    wizard = QWizard()
    wizard.setWindowTitle("PlexPulse Setup")
    wizard.setWindowIcon(QIcon(ICON_PATH))
    wizard.setMinimumSize(500, 400)
    wizard.setWizardStyle(QWizard.ModernStyle)

    login_page   = LoginPage()
    server_page  = ServerPage()
    user_page    = UserPage()
    prefs_page   = PreferencesPage()

    wizard.addPage(login_page)
    wizard.addPage(server_page)
    wizard.addPage(user_page)
    wizard.addPage(prefs_page)

    if wizard.exec() == QWizard.Accepted:
        config = {
            "auth_token":          state["auth_token"],
            "server_filter":       server_page.get_selected_servers(),
            "user_filter":         user_page.get_user_filter(),
            "media_priority":      prefs_page.get_priority(),
            "audiobook_libraries": prefs_page.get_audiobook_libraries(),
        }
        save_config(config)

        if restart_callback:
            restart_callback()

        return True

    return False


if __name__ == "__main__":
    run_setup()
