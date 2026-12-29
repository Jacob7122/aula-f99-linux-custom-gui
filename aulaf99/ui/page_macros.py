"""Macro editor."""
import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView, QMenu, QProgressBar,
                               QSpinBox, QTableWidget, QTableWidgetItem, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from .. import core
from . import common
from .common import button, label, panel, quiet, row
from .keymap import Recorder
from .session import macros_from_json, macros_to_json, read_json

ROLE = Qt.ItemDataRole.UserRole
KEY_NAMES = {**core.HID, **{0xE0 + i: ("Left " + n if i < 4 else n) for i, (_, n) in enumerate(core.MODS)}}


def text_of(e):
    try:
        return e.label() if e.kind != core.MODEV else KEY_NAMES[e.code] + (" down" if e.press else " up")
    except (IndexError, KeyError):
        return f"Unknown event {e.kind}/{e.code}"


def stuck(events):
    """Names of keys that go down and never up again."""
    down = {}
    for e in events:
        if e.kind <= core.BUTTON:
            down[e.kind, e.code] = e if e.press else None
    return [text_of(e).removesuffix(" down") for e in down.values() if e]


class MacrosPage(QWidget):
    title = "Macros"
    offline = True      # works without a keyboard

    def __init__(self, session, window):
        super().__init__()
        self.s, self.window_, self.index, self.shown = session, window, -1, -1
        self.folder = ""
        left, l = panel("Macros")
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setAccessibleName("Macros and folders")
        self.tree.currentItemChanged.connect(lambda it, _: self._picked(it))
        self.tree.itemDoubleClicked.connect(lambda *_: self.rename())
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(lambda p: self._menu().exec(self.tree.mapToGlobal(p)))
        self.new = button("New", self.new_macro, tip="New macro")
        self.up = button("↑", lambda: self.move(-1), tip="Move macro up")
        self.down = button("↓", lambda: self.move(1), tip="Move macro down")
        for b in (self.up, self.down):
            b.setFixedWidth(34)
        self.more = QToolButton()
        self.more.setText("More…")
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.more)
        menu.aboutToShow.connect(lambda: self._menu(menu))
        self.more.setMenu(menu)
        self.bar = QProgressBar()
        self.bar.setRange(0, core.STORE_MAX)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.used = label("", "dim", wrap=True)
        l.addWidget(self.tree, 1)
        l.addLayout(row(self.new, self.up, self.down, self.more))
        l.addWidget(self.bar)
        l.addWidget(self.used)
        left.setFixedWidth(270)

        self.mid, m = panel()
        self.name = label("", "head")
        self.table = QTableWidget(0, 2)
        self.table.setAccessibleName("Events of the macro")
        self.table.setHorizontalHeaderLabels(["Event", "Then wait (ms)"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 120)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setTabKeyNavigation(False)
        self.table.itemSelectionChanged.connect(self._event_picked)
        self.table.itemChanged.connect(self._delay_typed)
        self.ev_up = button("↑", lambda: self.move_event(-1), tip="Move event up")
        self.ev_down = button("↓", lambda: self.move_event(1), tip="Move event down")
        for b in (self.ev_up, self.ev_down):
            b.setFixedWidth(34)
        self.ev_del = button("Delete event", self.delete_events)
        self.warn = label("", "warn", wrap=True)
        m.addWidget(self.name)
        m.addWidget(self.table, 1)
        m.addWidget(self.warn)
        m.addLayout(row(self.ev_up, self.ev_down, self.ev_del))

        self.rec_panel, r = panel("Record")
        self.recorder = Recorder()
        self.frame = QFrame()
        self.frame.setProperty("role", "record")
        f = QVBoxLayout(self.frame)
        f.addWidget(self.recorder)
        self.frame.setMinimumHeight(110)
        self.rec = button("Record", self.toggle_record, "main")
        self.rec.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.recorder.stopped.connect(self._recorded)
        self.recorder.progress.connect(lambda n: self.recorder.setText(
            f"Recording: {n} event{'s' * (n != 1)}.\nMouse buttons and wheel count inside this box."))
        r.addWidget(self.frame, 1)
        r.addLayout(row(self.rec))

        self.ed_panel, e = panel("Add or change an event")
        self.kind, self.code, self.action = QComboBox(), QComboBox(), QComboBox()
        self.amount, self.delay = QSpinBox(), QSpinBox()
        self.kind.setAccessibleName("Kind of event")
        self.code.setAccessibleName("Key or button")
        self.action.setAccessibleName("Press or release")
        self.kind.addItem("Key", core.KEYEV)
        self.kind.addItem("Mouse button", core.BUTTON)
        self.kind.addItem("Mouse wheel", core.WHEEL)
        self.kind.addItem("Mouse move left / right", core.MOVE_X)
        self.kind.addItem("Mouse move up / down", core.MOVE_Y)
        self.action.addItem("Press and release", 2)
        self.action.addItem("Press only", 1)
        self.action.addItem("Release only", 0)
        self.amount.setRange(-127, 127)
        self.amount.setAccessibleName("Amount")
        self.delay.setRange(0, core.MAX_DELAY)
        self.delay.setValue(10)
        self.delay.setPrefix("then wait ")
        self.delay.setSuffix(" ms")
        self.delay.setAccessibleName("Wait after the event")
        self.kind.currentIndexChanged.connect(lambda _: self._kind())
        self.insert = button("Insert", self.insert_event)
        self.replace = button("Change selected", self.replace_event)
        for x in (self.kind, self.code, self.amount, self.action, self.delay):
            e.addWidget(x)
        e.addLayout(row(self.insert, self.replace))
        right = QVBoxLayout()
        right.setSpacing(12)
        right.addWidget(self.rec_panel, 1)
        right.addWidget(self.ed_panel)
        self.rec_panel.setFixedWidth(280)
        self.ed_panel.setFixedWidth(280)
        self._kind()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        h.addWidget(left)
        h.addWidget(self.mid, 1)
        h.addLayout(right)

    # ---- the list
    @property
    def macro(self):
        return self.s.macros[self.index] if 0 <= self.index < len(self.s.macros) else None

    def _menu(self, menu=None):
        menu = menu or QMenu(self)
        menu.clear()
        has = self.macro is not None
        for text, fn, on in (("New macro", self.new_macro, True), ("New folder…", self.new_folder, True), (None, 0, 0),
                             ("Rename…", self.rename, has or bool(self.folder)), ("Copy", self.copy, has),
                             ("Move to folder…", self.to_folder, has),
                             ("Delete…", self.delete, has or bool(self.folder)), (None, 0, 0),
                             ("Import…", self.import_, True), ("Export this macro…", lambda: self.export(False), has),
                             ("Export all…", lambda: self.export(True), bool(self.s.macros))):
            if text is None:
                menu.addSeparator()
            else:
                a = menu.addAction(text)
                a.setEnabled(on)
                a.triggered.connect(lambda _=0, fn=fn: fn())
        return menu

    def _picked(self, it):
        data = it.data(0, ROLE) if it else None
        self.recorder.stop()
        self.index = data if isinstance(data, int) else -1
        self.folder = data if isinstance(data, str) else (self.macro.folder if self.macro else "")
        self._show()

    def select(self, index):
        self.index = index
        self.refresh()

    def new_macro(self):
        self.s.set_macros(self.s.macros + [core.Macro(self.s.unique_name("Macro 1"), [], self.folder)])
        self.select(len(self.s.macros) - 1)

    def new_folder(self):
        name = common.prompt(self, "New folder", "Name. Use “/” for a folder in a folder.",
                             self.folder + "/" if self.folder else "")
        if name and name.strip("/ "):
            self.s.folders = sorted({*self.s.folders, name.strip("/ ")[:120]})
            self.folder, self.index = name.strip("/ ")[:120], -1
            self.s.set_macros(self.s.macros)

    def _all_folders(self):
        return sorted({p for f in (*self.s.folders, *(m.folder for m in self.s.macros)) if f
                       for p in ("/".join(f.split("/")[:i + 1]) for i in range(f.count("/") + 1))})

    def _refolder(self, old, new):
        fix = lambda f: new + f[len(old):] if f == old or f.startswith(old + "/") else f
        self.s.folders = sorted({fix(f).strip("/") for f in self.s.folders} - {""})
        out = copy.deepcopy(self.s.macros)
        for m in out:
            m.folder = fix(m.folder).strip("/")
        self.folder = new
        self.s.set_macros(out)

    def rename(self):
        if self.macro:
            name = common.prompt(self, "Rename macro", "Name", self.macro.name)
            if name:
                self.s.update_macro(self.index, core.Macro(self.s.unique_name(name, self.index), self.macro.events,
                                                           self.macro.folder))
        elif self.folder:
            name = common.prompt(self, "Rename folder", "Name", self.folder)
            if name and name.strip("/ "):
                self._refolder(self.folder, name.strip("/ ")[:120])

    def copy(self):
        m = copy.deepcopy(self.macro)
        m.name = self.s.unique_name(m.name)
        self.s.set_macros(self.s.macros + [m])
        self.select(len(self.s.macros) - 1)

    def to_folder(self):
        name = common.prompt(self, "Move to folder", "Folder name. Leave only “/” for no folder.", self.macro.folder or "/")
        if name is not None:
            m = copy.deepcopy(self.macro)
            m.folder = name.strip("/ ")[:120]
            self.s.folders = sorted({*self.s.folders, m.folder} - {""})
            self.s.update_macro(self.index, m)

    def delete(self):
        if self.macro:
            users = self.s.macro_users(self.index)
            text = f"Delete the macro “{self.macro.name}”?"
            if users:
                text += f"\n\n{len(users)} key{'s use' if len(users) > 1 else ' uses'} it and will go back to the default."
            if common.ask(self, "Delete macro", text, "Delete"):
                gone, self.index = self.index, -1
                self.s.reorder_macros([i for i in range(len(self.s.macros)) if i != gone])
                self.select(min(gone, len(self.s.macros) - 1))
        elif self.folder and common.ask(self, "Delete folder", f"Delete the folder “{self.folder}”?\n\n"
                                        "Macros in it are kept and move one level up.", "Delete"):
            self._refolder(self.folder, self.folder.rpartition("/")[0])

    def move(self, step):
        """Swap places with the neighbour in the same folder."""
        near = [i for i, m in enumerate(self.s.macros) if m.folder == self.macro.folder]
        at = near.index(self.index) + step
        if 0 <= at < len(near):
            order = list(range(len(self.s.macros)))
            other, mine = near[at], self.index
            order[mine], order[other] = order[other], order[mine]
            self.index = other
            self.s.reorder_macros(order)

    def import_(self, path=None):
        path = path or common.open_file(self, "Import macros")
        if not path:
            return
        try:
            new = macros_from_json(read_json(path))
        except ValueError as e:
            return self.s.message.emit(str(e), True)
        out = list(self.s.macros)
        used = {m.name for m in out}
        for m in new:
            base, n = m.name, 2
            while m.name in used:
                m.name = f"{base[:26]} {n}"
                n += 1
            used.add(m.name)
            out.append(m)
        self.s.set_macros(out)
        self.select(len(out) - 1)
        self.s.message.emit(f"Imported {len(new)} macro{'s' * (len(new) != 1)}.", False)

    def export(self, everything, path=None):
        ms = self.s.macros if everything else [self.macro]
        name = "macros" if everything else self.macro.name.replace("/", "-")
        path = path or common.save_file(self, "Export macros", name + ".json")
        if path:
            self.window_.write_file(path, macros_to_json(ms))

    # ---- events
    def _put(self, events, select=()):
        self.s.update_macro(self.index, core.Macro(self.macro.name, events, self.macro.folder))
        self.table.clearSelection()
        mode = self.table.selectionMode()
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        for r in select:
            self.table.selectRow(r)
        self.table.setSelectionMode(mode)

    def _rows(self):
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def _kind(self):
        k = self.kind.currentData()
        self.code.clear()
        for c, n in (KEY_NAMES if k == core.KEYEV else core.BUTTONS if k == core.BUTTON else {}).items():
            self.code.addItem(n, c)
        self.code.setVisible(k in (core.KEYEV, core.BUTTON))
        self.action.setVisible(k in (core.KEYEV, core.BUTTON))
        self.amount.setVisible(k >= core.MOVE_X)
        if k == core.WHEEL:
            self.amount.setValue(1)

    def _made(self):
        k, d = self.kind.currentData(), self.delay.value()
        if k >= core.MOVE_X:
            return [core.Event(k, self.amount.value(), True, d)]
        code, act = self.code.currentData(), self.action.currentData()
        make = (lambda p: core.Event.key(code, p, d)) if k == core.KEYEV else (lambda p: core.Event(k, code, p, d))
        return [make(True), make(False)] if act == 2 else [make(bool(act))]

    def insert_event(self):
        rows, ev, new = self._rows(), list(self.macro.events), self._made()
        at, action = rows[-1] + 1 if rows else len(ev), self.action.currentIndex()
        ev[at:at] = new
        self._put(ev, range(at, at + len(new)))
        self.action.setCurrentIndex(action)     # selecting rows changed it; the next key wants the same

    def replace_event(self):
        rows, ev = self._rows(), list(self.macro.events)
        if len(rows) == 1:
            new = self._made()
            ev[rows[0]:rows[0] + 1] = new
            self._put(ev, range(rows[0], rows[0] + len(new)))

    def delete_events(self):
        rows = self._rows()
        if rows:
            ev = [e for i, e in enumerate(self.macro.events) if i not in rows]
            self._put(ev, [min(rows[0], len(ev) - 1)] if ev else [])

    def move_event(self, step):
        rows, ev = self._rows(), list(self.macro.events)
        if not rows or rows[0] + step < 0 or rows[-1] + step >= len(ev):
            return
        for i in rows if step < 0 else reversed(rows):
            ev[i], ev[i + step] = ev[i + step], ev[i]
        self._put(ev, [i + step for i in rows])

    def _event_picked(self):
        rows = self._rows()
        for b in (self.ev_up, self.ev_down, self.ev_del):
            b.setEnabled(bool(rows))
        self.replace.setEnabled(len(rows) == 1)
        if len(rows) == 1 and self.macro and rows[0] < len(self.macro.events):
            e = self.macro.events[rows[0]]
            self.kind.setCurrentIndex(self.kind.findData(core.KEYEV if e.kind == core.MODEV else e.kind))
            if e.kind >= core.MOVE_X:
                self.amount.setValue(e.code)
            else:
                if self.code.findData(e.code) < 0:      # from a file or the keyboard, not in our list
                    self.code.addItem(text_of(e).rpartition(" ")[0], e.code)
                self.code.setCurrentIndex(self.code.findData(e.code))
                self.action.setCurrentIndex(1 if e.press else 2)
            self.delay.setValue(e.delay)

    def _delay_typed(self, it):
        if it.column() != 1:
            return
        ev, r = copy.deepcopy(self.macro.events), it.row()
        try:
            ev[r].delay = min(core.MAX_DELAY, max(0, int(it.text())))
        except ValueError:
            return self._show()
        self._put(ev, [r])

    # ---- recording
    def toggle_record(self):
        if self.recorder.on:
            self.recorder.stop()
            return
        if not self.macro:
            self.new_macro()
        self.recorder.setText("Recording. Type now.\nMouse buttons and wheel count inside this box.")
        self.rec.setText("Stop")
        self._mark(True)
        self.recorder.start()

    def _mark(self, on):
        self.frame.setProperty("on", "true" if on else "false")
        self.frame.style().unpolish(self.frame)
        self.frame.style().polish(self.frame)

    def _recorded(self):
        self.rec.setText("Record")
        self._mark(False)
        if self.macro and self.recorder.events:
            old = self.macro.events
            self._put(old + self.recorder.events)
            self.table.scrollToBottom()
        self._idle()

    def _idle(self):
        self.recorder.setText("Press Record and type. The real delays are kept."
                              + ("\nNew events go to the end." if self.macro and self.macro.events else ""))

    def hideEvent(self, e):
        self.recorder.stop()
        super().hideEvent(e)

    # ---- display
    def refresh(self):
        s = self.s
        if self.index >= len(s.macros):
            self.index = len(s.macros) - 1
        if self.index < 0 and s.macros and not self.folder:
            self.index = 0
        folders = self._all_folders()
        if self.macro:
            self.folder = self.macro.folder     # where a new macro goes
        elif self.folder not in folders:
            self.folder = ""
        with_items, current = {}, None
        self.tree.blockSignals(True)
        self.tree.clear()

        def parent(f):
            return with_items[f] if f else self.tree.invisibleRootItem()
        for f in folders:
            it = QTreeWidgetItem(parent(f.rpartition("/")[0]), [f.rpartition("/")[2]])
            it.setData(0, ROLE, f)
            font = it.font(0)
            font.setBold(True)
            it.setFont(0, font)
            with_items[f] = it
            if f == self.folder and self.index < 0:
                current = it
        for i, m in enumerate(s.macros):
            n = len(s.macro_users(i))
            it = QTreeWidgetItem(parent(m.folder), [f"{i + 1}. {m.name}" + (f"  ({n} key{'s' * (n > 1)})" if n else "")])
            it.setData(0, ROLE, i)
            if i == self.index:
                current = it
        self.tree.expandAll()
        self.tree.setCurrentItem(current)
        self.tree.blockSignals(False)
        used, error = s.macro_bytes()
        self.bar.setValue(used)
        self.used.setText(error or f"{used} of {core.STORE_MAX} bytes used in the keyboard")
        self.used.setProperty("role", "bad" if error else "dim")
        self.used.style().polish(self.used)
        self._show()

    def _show(self):
        m = self.macro
        self.name.setText(m.name if m else "No macro selected")
        for w in (self.table, self.insert, self.up, self.down):
            w.setEnabled(m is not None)
        events = m.events if m else []
        if self.index != self.shown:        # rows chosen in another macro
            self.shown = self.index
            self.table.clearSelection()
        keep = self._rows()
        self.table.blockSignals(True)
        self.table.setRowCount(len(events))
        for i, e in enumerate(events):
            a, b = QTableWidgetItem(text_of(e)), QTableWidgetItem(str(e.delay))
            a.setFlags(a.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(i, 0, a)
            self.table.setItem(i, 1, b)
        self.table.blockSignals(False)
        if any(r >= len(events) for r in keep):
            self.table.clearSelection()
        bad = stuck(events)
        self.warn.setText(f"Never released: {', '.join(bad)}. Add a release event." if bad else "")
        self.warn.setVisible(bool(bad))
        self._event_picked()
        if not self.recorder.on:
            self._idle()
