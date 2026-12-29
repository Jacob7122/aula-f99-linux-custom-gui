"""Profiles and Settings."""
import os, shutil, sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QListWidget, QVBoxLayout, QWidget)

from .. import core
from . import common
from .common import button, label, panel, quiet, row
from .session import clean_filename, read_json
from .worker import write_atomic


class ProfilesPage(QWidget):
    title = "Profiles"
    offline = True

    def __init__(self, session, window):
        super().__init__()
        self.s, self.window_ = session, window
        box, b = panel("Profiles on this computer")
        self.list = QListWidget()
        self.list.setAccessibleName("Profiles")
        self.list.currentRowChanged.connect(lambda _: self._buttons())
        self.list.itemDoubleClicked.connect(lambda _: self.use())
        self.empty = label("No profiles yet. Save your current setup to make the first one.", "dim", wrap=True)
        b.addWidget(self.empty)
        b.addWidget(self.list, 1)
        side, d = panel()
        self.save = button("Save current setup as…", self.save_as, "main")
        self.apply = button("Put on the keyboard", self.use)
        self.ren = button("Rename…", self.rename)
        self.dup = button("Copy", self.copy)
        self.rem = button("Delete…", self.delete)
        self.imp = button("Import…", self.import_)
        self.exp = button("Export…", self.export)
        d.addWidget(self.save)
        d.addWidget(self.apply)
        d.addLayout(row(self.ren, self.dup, self.rem))
        d.addLayout(row(self.imp, self.exp))
        d.addWidget(label("A profile holds lighting, custom colours, keys, macros and keyboard settings. "
                          "Putting one on the keyboard replaces all of these.", "dim", wrap=True))
        d.addStretch(1)
        d.addWidget(label("Original settings", "head"))
        self.backup = QComboBox()
        self.backup.setAccessibleName("Backup")
        self.backup_note = label("", "dim", wrap=True)
        self.restore = button("Restore my original settings", self.restore_original)
        d.addWidget(self.backup_note)
        d.addWidget(self.backup)
        d.addWidget(self.restore)
        side.setFixedWidth(330)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        h.addWidget(box, 1)
        h.addWidget(side)

    def name(self):
        it = self.list.currentItem()
        return it.text() if it else None

    def _do(self, fn, *args):
        """Run a file action and show what went wrong."""
        try:
            out = fn(*args)
        except (ValueError, OSError) as e:
            self.s.message.emit(getattr(e, "strerror", None) or str(e), True)
            out = None
        self.window_.profiles_changed()
        self.refresh()
        return out

    def _pick(self, name):
        for it in self.list.findItems(name or "", Qt.MatchFlag.MatchExactly):
            self.list.setCurrentItem(it)

    def _free(self, name, same=None):
        """A path for name, asking before replacing another profile."""
        p = self.s.profile_path(name)
        if p.exists() and p.stem != same and not common.ask(self, "Replace profile", f"Replace the profile “{p.stem}”?",
                                                            "Replace"):
            raise ValueError("Nothing was changed.")
        return p

    def save_as(self):
        name = common.prompt(self, "Save profile", "Name", self.name() or "My profile")
        if name:
            self._pick(self._do(lambda: self.s.save_profile(self._free(name).stem)))

    def use(self, name=None):
        name = name or self.name()
        if not name:
            return
        text = f"Put “{name}” on the keyboard? It replaces the current lighting, keys and macros."
        if self.s.changes():
            text += "\n\nYour unsaved changes will be lost."
        if common.ask(self, "Use profile", text, "Put on the keyboard"):
            self._do(self.s.apply_profile, name)

    def rename(self):
        old = self.name()
        new = old and common.prompt(self, "Rename profile", "Name", old)
        if new:
            def go():
                p = self._free(new, old)
                os.replace(self.s.profile_path(old), p)
                return p.stem
            self._pick(self._do(go))

    def copy(self):
        old = self.name()
        n = 2
        while self.s.profile_path(f"{old[:55]} {n}").exists():
            n += 1
        new = f"{old[:55]} {n}"
        self._do(shutil.copyfile, self.s.profile_path(old), self.s.profile_path(new))
        self._pick(new)

    def delete(self):
        name = self.name()
        if name and common.ask(self, "Delete profile", f"Delete the profile “{name}”? This cannot be undone.", "Delete"):
            self._do(lambda: self.s.profile_path(name).unlink())

    def import_(self, path=None):
        path = path or common.open_file(self, "Import profile")
        if path:
            def go():
                name = clean_filename(Path(path).stem)
                n, base = 2, name
                while self.s.profile_path(name).exists():
                    name = f"{base[:55]} {n}"
                    n += 1
                return self.s.import_profile(path, name)
            self._pick(self._do(go))

    def export(self, path=None):
        name = self.name()
        path = path or common.save_file(self, "Export profile", f"{name}.json")
        if path:
            self._do(lambda: self.window_.write_file(path, read_json(self.s.profile_path(name))))

    def restore_original(self):
        path = self.backup.currentData()
        if path and common.ask(self, "Restore original settings", "Put the settings from the first backup back on the "
                               "keyboard? They replace the current lighting, keys and macros.", "Restore"):
            self._do(self.s.restore_backup, Path(path))

    def _buttons(self):
        some, ready = self.name() is not None, self.s.can_write
        for b in (self.ren, self.dup, self.rem, self.exp):
            b.setEnabled(some)
        self.apply.setEnabled(some and ready)
        self.save.setEnabled(self.s.live is not None)
        self.restore.setEnabled(ready and self.backup.count() > 0)

    def refresh(self):
        names, now = self.s.profiles(), self.name()
        if names != [self.list.item(i).text() for i in range(self.list.count())]:
            self.list.clear()
            self.list.addItems(names)
            self._pick(now)
        self.empty.setVisible(not names)
        files = self.s.backups()
        if [str(f) for f in files] != [self.backup.itemData(i) for i in range(self.backup.count())]:
            self.backup.clear()
            for f in files:
                self.backup.addItem(f.stem, str(f))
        self.backup.setVisible(len(files) > 1)
        self.backup_note.setText("A copy of your keyboard's settings from before this app first changed them."
                                 if files else "There is no backup yet. It is made when a keyboard is first connected.")
        self._buttons()


def desktop_quote(s):
    """One argument of Exec= in a .desktop file: quoted, then escaped once more as a string value."""
    return '"' + "".join("\\\\" + c.replace("\\", "\\\\") if c in '"\\`$' else "%%" if c == "%" else c for c in str(s)) + '"'


def autostart_text():
    exe = os.environ.get("APPIMAGE") or shutil.which("aula-f99")
    root = Path(core.__file__).resolve().parent.parent
    cmd = desktop_quote(exe) if exe else \
        f"env {desktop_quote(f'PYTHONPATH={root}')} {desktop_quote(sys.executable)} -m aulaf99"
    return ("[Desktop Entry]\nType=Application\nName=F99 Control\nComment=Start in the tray\n"
            f"Exec={cmd} --tray\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


class SettingsPage(QWidget):
    title = "Settings"
    offline = True

    def __init__(self, session, window):
        super().__init__()
        self.s, self.window_ = session, window
        kb, k = panel("Keyboard")
        self.kb = kb
        self.sleep, self.debounce, self.os = QComboBox(), QComboBox(), QComboBox()
        for v, n in sorted(core.SLEEP.items(), key=lambda x: x[0] or 999):
            self.sleep.addItem(n, v)
        for v in range(5):
            self.debounce.addItem(f"{v + 1} ms", v)
        for v, n in core.OS_MODES.items():
            self.os.addItem(n, v)
        self.win = QCheckBox("Lock the Windows key")
        for w, n, t in ((self.sleep, "sleep", "Sleep"), (self.debounce, "debounce", "Debounce"), (self.os, "os_mode",
                                                                                                 "System mode")):
            w.setAccessibleName(t)
            w.activated.connect(lambda _, w=w, n=n: session.set_cfg(**{n: w.currentData()}))
        self.win.toggled.connect(lambda v: session.set_cfg(winlock=int(v)))
        form = QFormLayout()
        form.setVerticalSpacing(8)
        form.addRow("Sleep after (without cable)", self.sleep)
        form.addRow("Debounce", self.debounce)
        form.addRow("", label("Higher values stop double key presses, but add a little delay.", "dim", wrap=True))
        form.addRow("System mode", self.os)
        form.addRow("", label("Changed keys may only work in Windows mode.", "dim", wrap=True))
        form.addRow("", self.win)
        k.addLayout(form)
        k.addStretch(1)

        app, a = panel("This app")
        self.auto = QCheckBox("Start at login, in the tray")
        self.tray = QCheckBox("Keep running in the tray when I close the window")
        self.auto.toggled.connect(self._autostart)
        self.tray.toggled.connect(self._tray)
        self.tray_note = label("This desktop has no system tray.", "dim")
        for w in (self.auto, self.tray, self.tray_note):
            a.addWidget(w)
        about, i = panel("Device")
        self.model, self.ident = label(""), label("", "dim")
        self.reread = button("Read the keyboard again", session.reload,
                             tip="Use this after changing something with the Fn keys")
        self.ident.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        i.addWidget(self.model)
        i.addWidget(self.ident)
        i.addLayout(row(self.reread))
        reset, r = panel("Factory defaults")
        r.addWidget(label("Puts all keys back to their defaults and all effects to the standard colours. "
                          "Macros, custom colours, profiles and the settings on this page stay.", "dim", wrap=True))
        self.reset = button("Restore factory defaults…", self.factory)
        r.addLayout(row(self.reset))
        side = QVBoxLayout()
        side.setSpacing(12)
        for w in (about, app, reset):
            side.addWidget(w)
        side.addStretch(1)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        left = QVBoxLayout()
        left.addWidget(kb)
        left.addStretch(1)
        h.addLayout(left, 1)
        h.addLayout(side, 1)

    def _autostart(self, on):
        path = self.window_.autostart_file
        try:
            write_atomic(path, autostart_text()) if on else path.unlink(missing_ok=True)
        except OSError as e:
            self.s.message.emit(f"Could not change the login setting: {e.strerror}", True)
        self.refresh()

    def _tray(self, on):
        self.s.settings["close_to_tray"] = on
        self.s.save_settings()

    def factory(self):
        text = "Put all keys and effect colours back to the factory defaults?"
        if self.s.changes():
            text += "\n\nYour unsaved changes will be lost."
        if common.ask(self, "Factory defaults", text, "Restore defaults"):
            self.s.factory_reset()

    def refresh(self):
        s = self.s
        self.kb.setEnabled(s.live is not None and s.status != "readonly" and not s.busy)
        for w, n in ((self.sleep, "sleep"), (self.debounce, "debounce"), (self.os, "os_mode")):
            quiet(w, w.setCurrentIndex, w.findData(s.cfg(n)))
        quiet(self.win, self.win.setChecked, bool(s.cfg("winlock")))
        quiet(self.auto, self.auto.setChecked, self.window_.autostart_file.exists())
        quiet(self.tray, self.tray.setChecked, s.settings["close_to_tray"])
        has = self.window_.has_tray
        self.tray.setEnabled(has)
        self.tray_note.setVisible(not has)
        self.model.setText(s.model or ("Unknown model" if s.identity else "No keyboard has been connected yet"))
        self.ident.setText(f"Identity: {s.identity.hex(' ')}" if s.identity else "")
        self.reread.setEnabled(s.status in ("ready", "readonly") and not s.busy)
        self.reset.setEnabled(s.can_write)
