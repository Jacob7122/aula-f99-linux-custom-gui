"""Key assignment."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QListView,
                               QListWidget, QListWidgetItem, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from .. import core
from . import common
from .board import Board
from .common import button, label, panel, quiet, row
from .keymap import ComboCatcher

LAYERS = ("Base", "Fn", "Fn2", "Tap")
KEY_OF = {k.slot: k for k in core.KEYS}
HELP = ("What each key does on its own.", "What a key does while you hold Fn.",
        "What a key does while you hold Fn2.", "A second function for a key. It needs Tap switched on.")
MOUSE_NOTE = "Mouse actions are stored, but not confirmed to work on the F99."
TAP_NOTE = "Tap functions are stored, but not confirmed to work on the F99. They may fire on a tap or on a hold."
MODE2_NOTE = ("It keeps going after you release the key; what stops it is not confirmed. If it does not stop: unplug the "
              "keyboard, plug it in again, reopen this app and change that key.")


def say(session, layer, code):
    if layer and code == core.DISABLED:
        return "Not set"
    try:
        return core.describe(code, session.macros)
    except IndexError:
        return "Unknown " + code.hex(" ")


class KeysPage(QWidget):
    title = "Keys"

    def __init__(self, session, window):
        super().__init__()
        self.s, self.window_, self.layer = session, window, 0
        self.board = Board("one", "Keys to assign")
        self.board.selected_changed.connect(self._picked)
        self.group = QButtonGroup(self)
        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        for i, n in enumerate(LAYERS):
            b = button(n, checkable=True, tip=f"{n} layer")
            self.group.addButton(b, i)
            tabs.addWidget(b)
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self.set_layer)
        self.help = label("", "dim")
        self.tap = QCheckBox("Tap on")
        self.time = QSpinBox()
        self.time.setRange(20, 5100)
        self.time.setSingleStep(20)
        self.time.setSuffix(" ms, approx.")
        self.time.setAccessibleName("Tap time")
        self.tap.toggled.connect(lambda on: session.set_cfg(tap_time=self.time.value() // 20 if on else 0))
        self.time.editingFinished.connect(self._time_done)
        self.time.valueChanged.connect(lambda _: self._time())
        tabs.addSpacing(8)
        tabs.addWidget(self.help)
        tabs.addStretch(1)
        tabs.addWidget(self.tap)
        tabs.addWidget(self.time)
        self.warn = label("", "warn", wrap=True)

        info, i = panel()
        self.name = label("", "head")
        self.now = label("", wrap=True)
        self.was = label("", "dim", wrap=True)
        self.off = button("Disable", lambda: self.assign(core.DISABLED))
        self.reset = button("Reset key", self._reset_key)
        self.reset_all = button("Reset layer", self._reset_layer)
        self.count = label("", "dim", wrap=True)
        for x in (self.name, self.now, self.was):
            i.addWidget(x)
        i.addLayout(row(self.off, self.reset))
        i.addStretch(1)
        i.addWidget(self.count)
        i.addLayout(row(self.reset_all))
        info.setFixedWidth(230)

        self.tabs = QTabWidget()
        self.picks = {}
        for cat, codes in core.CATEGORIES.items():
            w = QListWidget()
            w.setObjectName("picks")
            w.setFlow(QListView.Flow.LeftToRight)
            w.setWrapping(True)
            w.setResizeMode(QListView.ResizeMode.Adjust)
            w.setAccessibleName(f"{cat} functions")
            for n, c in codes.items():
                it = QListWidgetItem(n)
                it.setData(Qt.ItemDataRole.UserRole, c)
                w.addItem(it)
            w.itemClicked.connect(lambda it: self.assign(bytes(it.data(Qt.ItemDataRole.UserRole))))
            w.itemActivated.connect(lambda it: self.assign(bytes(it.data(Qt.ItemDataRole.UserRole))))
            self.picks[cat] = w
            page = w
            if cat == "Mouse":
                page = QWidget()
                pv = QVBoxLayout(page)
                pv.setContentsMargins(0, 6, 0, 0)
                self.mouse_note = label(MOUSE_NOTE, "warn", wrap=True)
                pv.addWidget(self.mouse_note)
                pv.addWidget(w, 1)
            self.tabs.addTab(page, cat.replace("&", "&&"))
        self.tabs.addTab(self._combo_tab(), "Combination")
        self.tabs.addTab(self._macro_tab(), "Macro")
        pick, p = panel()
        p.addWidget(self.tabs)
        self.picker = pick
        low = QHBoxLayout()
        low.setSpacing(12)
        low.addWidget(info)
        low.addWidget(pick, 1)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        v.addLayout(tabs)
        v.addWidget(self.warn)
        v.addWidget(self.board)
        v.addLayout(low, 1)

    def _combo_tab(self):
        w = QWidget()
        g = QGridLayout()
        self.mods = {}
        for i, (m, n) in enumerate(core.MODS):
            c = QCheckBox(n if m > 8 else "Left " + n)
            self.mods[m] = c
            g.addWidget(c, i // 4, i % 4)
        self.key = QComboBox()
        self.key.setAccessibleName("Key in the combination")
        self.key.addItem("No key", 0)
        for c, n in core.HID.items():
            self.key.addItem(n, c)
        self.catch = ComboCatcher()
        self.catch.setProperty("role", "record")
        self.catch.setMinimumHeight(44)
        self.catch.caught.connect(self._caught)
        self.use_combo = button("Assign combination", self._combo, "main")
        v = QVBoxLayout(w)
        v.setContentsMargins(4, 8, 4, 0)
        v.addWidget(self.catch)
        v.addLayout(g)
        v.addLayout(row(label("Key"), self.key, self.use_combo))
        v.addStretch(1)
        return w

    def _macro_tab(self):
        w = QWidget()
        self.macro, self.mode, self.times = QComboBox(), QComboBox(), QSpinBox()
        self.macro.setAccessibleName("Macro")
        self.macro.setMinimumWidth(180)
        self.mode.setAccessibleName("Repeat")
        for m, n in core.REPEAT.items():
            self.mode.addItem(n, m)
        self.times.setRange(1, 255)
        self.times.setAccessibleName("Number of times")
        self.times.setSuffix(" ×")
        self.mode_note = label(MODE2_NOTE, "warn", wrap=True)
        self.mode_note.hide()
        self.mode.currentIndexChanged.connect(lambda _: self._mode())
        self.use_macro = button("Assign macro", self._macro, "main")
        self.no_macro = label("There are no macros yet. Make one on the Macros page.", "dim")
        v = QVBoxLayout(w)
        v.setContentsMargins(4, 8, 4, 0)
        v.addLayout(row(label("Macro"), self.macro))
        v.addLayout(row(self.mode, self.times))
        v.addWidget(self.mode_note)
        v.addLayout(row(self.use_macro))
        v.addWidget(self.no_macro)
        v.addStretch(1)
        return w

    # ---- actions
    def slot(self):
        return next(iter(self.board.selected), None)

    def set_layer(self, n):
        self.layer = n
        self.group.button(n).setChecked(True)
        self.refresh()
        self._load_macro()

    def _picked(self):
        self._show_key()
        self._load_macro()

    def _load_macro(self):
        """Show the macro and repeat rule that the chosen key has now."""
        code = self.s.binding(self.layer, self.slot()) if self.slot() is not None else core.DISABLED
        if code[0] == 3 and code[3] < self.macro.count() and self.mode.findData(code[1]) >= 0:
            self.macro.setCurrentIndex(code[3])
            self.mode.setCurrentIndex(self.mode.findData(code[1]))
            if code[1] == 1:
                self.times.setValue(code[2])

    def _mode(self):
        self.times.setEnabled(self.mode.currentData() == 1)
        self.mode_note.setVisible(self.mode.currentData() == 2)

    def assign(self, code):
        s = self.slot()
        if s is not None and not core.protected(self.layer, s):
            self.s.set_binding(self.layer, s, code)

    def _factory(self, slot):
        return core.get_binding(core.factory_layer(self.layer), slot)

    def _reset_key(self):
        self.assign(self._factory(self.slot()))

    def _reset_layer(self):
        n = LAYERS[self.layer]
        if common.ask(self, "Reset layer", f"Put every key of the {n} layer back to its default?", "Reset layer"):
            self.s.reset_layer(self.layer)

    def _caught(self, mods, hid):
        for m, c in self.mods.items():
            c.setChecked(bool(mods & m))
        self.key.setCurrentIndex(max(0, self.key.findData(hid)))

    def _combo(self):
        mods = sum(m for m, c in self.mods.items() if c.isChecked())
        if mods or self.key.currentData():
            self.assign(core.combo(mods, self.key.currentData()))
        else:
            self.s.message.emit("Choose at least one key.", True)

    def _macro(self):
        if self.macro.currentIndex() >= 0:
            mode = self.mode.currentData()
            self.assign(core.macro_binding(self.macro.currentIndex(), mode, self.times.value() if mode == 1 else 1))

    def _time(self):
        units = max(1, round(self.time.value() / 20))
        if self.s.cfg("tap_time") and self.s.cfg("tap_time") != units:
            self.s.set_cfg(tap_time=units)

    def _time_done(self):
        self._time()
        if self.s.cfg("tap_time"):      # show the step that is really stored
            quiet(self.time, self.time.setValue, self.s.cfg("tap_time") * 20)

    # ---- display
    def refresh(self):
        s, n = self.s, self.layer
        self.help.setText(HELP[n])
        for w in (self.tap, self.time):
            w.setVisible(n == 3)
        t = s.cfg("tap_time")
        quiet(self.tap, self.tap.setChecked, bool(t))
        self.time.setEnabled(bool(t))
        if t and not self.time.hasFocus():
            quiet(self.time, self.time.setValue, t * 20)
        elif not t:
            quiet(self.time, self.time.setValue, 200)
        warn = []
        if s.cfg("os_mode"):
            warn.append(f"The keyboard is in {core.OS_MODES.get(s.cfg('os_mode'), 'another')} mode. Changed keys may only "
                        "work in Windows mode (Settings).")
        if n == 2 and not any(s.binding(m, k.slot) == core.CATEGORIES["Keyboard"]["Fn2"] for m in (0, 1)
                              for k in core.KEYS):
            warn.append("No key is Fn2 yet. Give a key the function “Fn2” in the Base layer to reach this layer.")
        if n == 3:
            warn.append(TAP_NOTE)
        self.warn.setText("\n".join(warn))
        self.warn.setVisible(bool(warn))
        b = self.board
        b.notes, b.marked = {}, set()
        for k in core.KEYS:
            code = s.binding(n, k.slot)
            changed = code != self._factory(k.slot)
            if changed or (n and code != core.DISABLED):
                b.notes[k.slot] = say(s, n, code)
            if changed:
                b.marked.add(k.slot)
        b.locked = {k.slot for k in core.KEYS if core.protected(n, k.slot)}
        b.update()
        self.count.setText(f"{len(b.marked)} changed key{'s' * (len(b.marked) != 1)} in this layer")
        self.reset_all.setEnabled(bool(b.marked))
        at = self.macro.currentIndex()
        names = [f"{i + 1}. {m.name}" for i, m in enumerate(s.macros)]
        if names != [self.macro.itemText(i) for i in range(self.macro.count())]:
            self.macro.clear()
            self.macro.addItems(names)
            self.macro.setCurrentIndex(min(max(at, 0), len(names) - 1))
        self.no_macro.setVisible(not names)
        self._show_key()

    def _show_key(self):
        slot = self.slot()
        locked = slot is not None and core.protected(self.layer, slot)
        ok = slot is not None and not locked
        self.picker.setEnabled(ok)
        self.off.setEnabled(ok)
        self.reset.setEnabled(ok and slot in self.board.marked)
        self.use_macro.setEnabled(ok and bool(self.s.macros))
        self.was.setVisible(slot is not None)
        if slot is None:
            self.name.setText("No key selected")
            self.now.setText("Click a key to change it.")
            return
        code = self.s.binding(self.layer, slot)
        self.name.setText(core.describe(KEY_OF[slot].base) + " key")
        self.now.setText("Now: " + say(self.s, self.layer, code))
        self.was.setText("This key stays as it is, so that Fn + Esc can always reset the keyboard." if locked
                         else "Default: " + say(self.s, self.layer, self._factory(slot)))
        for w in self.picks.values():
            hit = next((w.item(i) for i in range(w.count())
                        if bytes(w.item(i).data(Qt.ItemDataRole.UserRole)) == code), None)
            w.setCurrentItem(hit)
            if not hit:
                w.clearSelection()
