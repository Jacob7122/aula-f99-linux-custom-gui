"""Main window, tray and start-up."""
import argparse, fcntl, hashlib, json, os, signal, sys, time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QListWidget, QMainWindow, QMenu, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

from .. import core
from . import common, theme
from .common import button, label
from .fake import FakeBackend, FakeKeyboard
from .page_keys import KeysPage
from .page_live import LivePage
from .page_light import ColorsPage, LightPage
from .page_macros import MacrosPage
from .page_more import ProfilesPage, SettingsPage
from .page_music import MusicPage
from .session import Session
from .worker import RealBackend, Worker, write_atomic

RULE = ('SUBSYSTEM=="hidraw", ATTRS{idVendor}=="258a", ATTRS{idProduct}=="010c", TAG+="uaccess"')
RULE_COMMAND = (f"echo '{RULE}' | sudo tee /etc/udev/rules.d/70-aula-f99.rules && sudo udevadm control --reload && "
                "sudo udevadm trigger --subsystem-match=hidraw --action=add")
BANNERS = {
    "searching": "Looking for the keyboard…",
    "none": "No keyboard found. Connect the AULA F99 with its USB cable.",
    "noperm": "The keyboard is connected, but Linux does not let you configure it yet. Copy the command, run it once in "
              "a terminal, and this app will connect by itself. It adds the rule 70-aula-f99.rules, which lets "
              "programs you run read and configure keyboards with this USB ID, and asks for your password.",
    "busy": "Another program is using the keyboard. Close it, and this app will connect by itself.",
    "unplugged": "The keyboard was unplugged. Your unsaved changes are kept; plug it in again to go on.",
}


class Window(QMainWindow):
    def __init__(self, session, demo=False, autostart_file=None):
        super().__init__()
        self.s, self.demo = session, demo
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.autostart_file = autostart_file or config / "autostart/aula-f99.desktop"
        self.has_tray = QSystemTrayIcon.isSystemTrayAvailable()
        self.quitting = False
        self.setWindowTitle("F99 Control" + (" (demo)" if demo else ""))
        self.setMinimumSize(1060, 680)
        self.resize(1160, 760)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setAccessibleName("Pages")
        self.stack = QStackedWidget()
        self.pages = {}
        for cls in (LightPage, ColorsPage, KeysPage, MacrosPage, LivePage, MusicPage, ProfilesPage,
                    SettingsPage):
            p = cls(session, self)
            self.pages[cls.title] = p
            self.nav.addItem(cls.title)
            self.stack.addWidget(p)
        self.live, self.music = self.pages["Live"], self.pages["Music"]
        self.nav.currentRowChanged.connect(self._go)
        self.state = label("", "dim", wrap=True)
        side = QFrame()
        side.setObjectName("side")
        side.setStyleSheet(f"QFrame#side {{ background: {theme.PANEL}; }}")
        side.setFixedWidth(170)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 12, 0, 12)
        sv.addWidget(self.nav, 1)
        inner = QHBoxLayout()
        inner.setContentsMargins(16, 0, 10, 0)
        inner.addWidget(self.state)
        sv.addLayout(inner)

        self.head = label("", "title")
        self.banner = QFrame()
        self.banner.setProperty("role", "banner")
        bh = QHBoxLayout(self.banner)
        bh.setContentsMargins(14, 8, 14, 8)
        self.banner_text = label("", wrap=True)
        bh.addWidget(self.banner_text, 1)
        self.copy_rule = button("Copy command", lambda: QApplication.clipboard().setText(RULE_COMMAND), "main")
        bh.addWidget(self.copy_rule)
        self.toast = label("", "dim", wrap=True)
        self.toast_timer = QTimer(self, singleShot=True)
        self.toast_timer.timeout.connect(lambda: self._toast("", False))
        self.revert = button("Revert", session.revert, tip="Go back to what is stored in the keyboard")
        self.apply = button("Apply", session.apply, "main", tip="Write the changes to the keyboard (Ctrl+S)")
        foot = QHBoxLayout()
        foot.addWidget(self.toast, 1)
        foot.addWidget(self.revert)
        foot.addWidget(self.apply)
        main = QVBoxLayout()
        main.setContentsMargins(18, 12, 18, 12)
        main.setSpacing(10)
        main.addWidget(self.head)
        main.addWidget(self.banner)
        main.addWidget(self.stack, 1)
        main.addLayout(foot)
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(side)
        h.addLayout(main, 1)
        self.setCentralWidget(root)
        QShortcut(QKeySequence.StandardKey.Save, self, self.apply.click)
        QShortcut(QKeySequence.StandardKey.Quit, self, self.quit)
        QShortcut(QKeySequence.StandardKey.Refresh, self, session.reload)

        session.changed.connect(self.refresh)
        session.status_changed.connect(self.refresh)
        session.message.connect(self._toast)
        self.tray = None
        if self.has_tray:
            self._make_tray()
        self.nav.setCurrentRow(0)

    # ---- pages
    @property
    def page(self):
        return self.stack.currentWidget()

    def go(self, title):
        self.nav.setCurrentRow(list(self.pages).index(title))

    def _go(self, i):
        self.stack.setCurrentIndex(i)
        self.head.setText(self.page.title)
        self.refresh()

    def refresh(self):
        s, p = self.s, self.page
        p.setEnabled(not s.busy and (getattr(p, "offline", False) or
                                     (s.live is not None and s.status != "readonly")) or p in (self.live, self.music))
        p.refresh()
        changes = s.changes()
        self.revert.setEnabled(bool(changes) and not s.busy)
        self.apply.setEnabled(bool(changes) and s.can_write)
        if s.status == "ready":
            text = ""
        elif s.status == "readonly":
            text = (f"No backup of your keyboard could be saved ({s.backup_error}). Nothing will be written until that "
                    "works." if s.backup_error else f"This keyboard is an unknown model ({s.identity.hex(' ')}). "
                    "You can look, but this app will not write to it.")
        else:
            text = BANNERS.get(s.status) or f"The keyboard does not answer: {s.detail} Trying again…"
        self.banner_text.setText(text)
        self.copy_rule.setVisible(s.status == "noperm")
        self.banner.setVisible(bool(text))
        self.state.setText({"ready": f"{s.model}\nconnected", "readonly": "Read-only"}.get(s.status, "Not connected"))
        if not self.toast_timer.isActive() or (s.busy and not s.hush):
            self._idle()
        if self.tray:
            self.tray.setIcon(theme.icon(s.status == "ready"))
            for a, page in ((self.tray_live, self.live), (self.tray_music, self.music)):
                a.setEnabled(page.on or s.status == "ready")

    def _idle(self):
        names = {"config": "settings", "palette": "colours", "perkey": "custom colours", "macros": "macros",
                 **{f"layer{i}": "keys" for i in range(4)}}
        parts = list(dict.fromkeys(names[n] for n in self.s.changes()))
        self._say(self.s.busy or ("Not applied yet: " + ", ".join(parts) if parts else ""), "warn" if parts else "dim")

    def _say(self, text, role):
        self.toast.setText(text)
        self.toast.setProperty("role", role)
        self.toast.style().unpolish(self.toast)
        self.toast.style().polish(self.toast)

    def _toast(self, text, bad):
        if text:
            self._say(text, "bad" if bad else "dim")
            self.toast_timer.start(12000 if bad else 4000)
            if bad and self.tray and not self.isVisible():      # e.g. a profile chosen in the tray menu
                self.tray.showMessage("F99 Control", text, QSystemTrayIcon.MessageIcon.Warning)
        else:
            self._idle()

    def write_file(self, path, obj):
        """Export obj as JSON to a place the user chose."""
        try:
            write_atomic(Path(path), json.dumps(obj, indent=1))
            self.s.message.emit(f"Saved {Path(path).name}.", False)
        except OSError as e:
            self.s.message.emit(f"Could not save the file: {e.strerror}", True)

    # ---- live effects and music
    def streaming(self):
        return self.live.on or self.music.on

    def live_changed(self):
        self.refresh()
        if self.tray:
            common.quiet(self.tray_live, self.tray_live.setChecked, self.live.on)

    def music_changed(self):
        self.refresh()
        if self.tray:
            common.quiet(self.tray_music, self.tray_music.setChecked, self.music.on)

    # ---- tray
    def _make_tray(self):
        self.tray = QSystemTrayIcon(theme.icon(False), self)
        self.tray.setToolTip("F99 Control")
        m = self.tray_menu = QMenu()
        m.addAction("Show", self.show_up)
        self.tray_live = m.addAction("Live effect")
        self.tray_live.setCheckable(True)
        self.tray_live.toggled.connect(lambda on: self.live.start() if on else self.live.stop())
        self.tray_music = m.addAction("Music mode")
        self.tray_music.setCheckable(True)
        self.tray_music.toggled.connect(lambda on: self.music.start() if on else self.music.stop())
        self.tray_profiles = m.addMenu("Profiles")
        m.addSeparator()
        m.addAction("Quit", self.quit)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda why: why == QSystemTrayIcon.ActivationReason.Trigger and
                                    (self.hide() if self.isVisible() and self.isActiveWindow() else self.show_up()))
        self.profiles_changed()
        self.tray.show()

    def profiles_changed(self):
        if not self.tray:
            return
        self.tray_profiles.clear()
        names = self.s.profiles()
        for n in names:
            self.tray_profiles.addAction(n.replace("&", "&&"), lambda n=n: self._tray_profile(n))
        self.tray_profiles.setEnabled(bool(names))

    def _tray_profile(self, name):
        if self.s.changes():         # needs the question about unsaved changes
            self.show_up()
            self.go("Profiles")
            self.pages["Profiles"].use(name)
        else:
            self.pages["Profiles"]._do(self.s.apply_profile, name)

    def show_up(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    # ---- closing
    def closeEvent(self, e):
        if self.quitting:
            return e.accept()
        e.ignore()
        if self.tray and self.s.settings["close_to_tray"]:
            self.hide()
            if self.s.settings["tray_hint"]:
                self.tray.showMessage("F99 Control", "Still running here. Use Quit to close it.")
                self.s.settings["tray_hint"] = False
                self.s.save_settings()
        else:
            self.quit()

    def quit(self):
        if self.s.changes():
            self.show_up()
            if not common.ask(self, "Quit", "Some changes are not on the keyboard yet. Quit without applying them?", "Quit"):
                return
        self.quitting = True
        QApplication.quit()

    def shut_down(self):
        self.live.stop()
        self.music.stop()
        self.s.worker.stop()


def make(backend, data, demo=False, autostart_file=None):
    worker = Worker(backend, data)
    session = Session(worker, data)
    return Window(session, demo, autostart_file)


def only_copy(word):
    """-> the server that later copies talk to, or None if a copy runs already (it is sent the word)."""
    lock = None
    try:
        core.DATA.mkdir(parents=True, exist_ok=True)
        lock = open(core.DATA / "app.lock", "w")
    except OSError:
        pass
    name = "aula-f99-" + hashlib.sha256(str(core.DATA).encode()).hexdigest()[:12]
    for _ in range(50):
        s = QLocalSocket()
        s.connectToServer(name)
        if s.waitForConnected(300):
            s.write(word)
            s.waitForBytesWritten(300)
            return None
        if not lock:
            break
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:              # another copy is just starting
            time.sleep(.1)
    else:
        return None
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.lock = lock               # held as long as the server
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(name)
    return server


def main(argv=None):
    ap = argparse.ArgumentParser(prog="aula-f99", description="Settings for the AULA F99 keyboard")
    ap.add_argument("--demo", action="store_true", help="use a pretend keyboard; nothing real is touched")
    ap.add_argument("--tray", action="store_true", help="start hidden in the system tray")
    args = ap.parse_args(argv)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("aula-f99")
    app.setDesktopFileName("aula-f99")
    app.setQuitOnLastWindowClosed(False)
    theme.install(app)

    server = None
    if not args.demo:                # one copy at a time: a second start shows the first
        server = only_copy(b"tray" if args.tray else b"show")
        if server is None:
            return 0
    if args.demo:
        files = sorted((core.DATA / "backups").glob("original-*.json"))
        kb = FakeKeyboard.from_backup(files[0], delay=.15) if files else FakeKeyboard(delay=.15)
        data = core.DATA / "demo"
        win = make(FakeBackend(kb), data, True, data / "autostart.desktop")
    else:
        win = make(RealBackend(), core.DATA)
    if server:
        def knock():
            c = server.nextPendingConnection()
            c.readyRead.connect(lambda: bytes(c.readAll().data()) == b"show" and win.show_up())
            c.disconnected.connect(c.deleteLater)
        server.newConnection.connect(knock)
    win.s.worker.start()
    if not (args.tray and win.has_tray):
        win.show()
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    beat = QTimer()                  # lets Python see signals
    beat.start(500)
    beat.timeout.connect(lambda: None)
    code = app.exec()
    win.shut_down()
    return code
