"""Live effects: computed here, streamed to the keys, never stored."""
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout,
                               QWidget)

from .board import Board
from .common import ColorButton, Level, button, label, panel, row

ROLE = Qt.ItemDataRole.UserRole


class LivePage(QWidget):
    title = "Live"
    failed = Signal(object, str)     # crosses from the player's thread

    def __init__(self, session, window):
        super().__init__()
        self.s, self.window_ = session, window
        self.live, self.player, self.sample, self.last, self.begun = None, None, None, None, 0.0
        self.problem = ""
        try:
            from .. import live
            self.live = live
        except Exception as e:       # numpy is missing
            self.problem = f"Live effects are not available ({e})."
        engines = self.live.ENGINES if self.live else {}
        self.failed.connect(self._failed)
        self.board = Board(name="Live picture")
        self.list = QListWidget()
        self.list.setAccessibleName("Live effect")
        self.list.setFixedWidth(180)
        for key, cls in engines.items():
            it = QListWidgetItem(cls.name)
            it.setData(ROLE, key)
            it.setToolTip(cls.description)
            self.list.addItem(it)
        box, b = panel()
        self.name, self.about = label("", "head"), label("", "dim")
        self.switch = button("Start", self.toggle, "main")
        self.switch.setMinimumWidth(96)
        self.note = label("", "dim", wrap=True)
        line = row(self.switch, stretch=False)
        line.addWidget(self.note, 1)
        self.form = QWidget()
        self.grid = QGridLayout(self.form)
        self.grid.setContentsMargins(0, 4, 0, 0)
        self.grid.setHorizontalSpacing(24)
        self.grid.setVerticalSpacing(7)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)
        b.addWidget(self.name)
        b.addWidget(self.about)
        b.addLayout(line)
        b.addWidget(self.form)
        b.addStretch(1)
        low = QHBoxLayout()
        low.setSpacing(12)
        low.addWidget(self.list)
        low.addWidget(box, 1)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addWidget(self.board)
        v.addLayout(low, 1)
        self.rows = []
        self.save = QTimer(self, singleShot=True, interval=600)
        self.save.timeout.connect(session.save_settings)
        self.tick = QTimer(self, interval=62)
        self.tick.timeout.connect(self._tick)
        self.list.currentItemChanged.connect(lambda it, _: it and self._choose(it.data(ROLE)))
        if engines:
            saved = session.settings["live"]
            self.list.setCurrentRow(list(engines).index(saved) if saved in engines else 0)

    # ---- the engine
    @property
    def key(self):
        return self.list.currentItem().data(ROLE)

    @property
    def on(self):
        return bool(self.player and self.player.running)

    def values(self):
        """The saved options of this engine, as far as they still make sense."""
        saved, out = self.s.settings["live_options"].get(self.key), {}
        for o in self.live.ENGINES[self.key].options:
            try:
                out[o.id] = o.check(saved[o.id])
            except (KeyError, TypeError, ValueError):
                out[o.id] = o.default
        return out

    def _make(self):
        return self.live.ENGINES[self.key](seed=int(time.time()), **self.values())

    def _choose(self, key):
        if self.s.settings["live"] != key:
            self.s.settings["live"] = key
            self.save.start()
        self.problem = ""
        self._build()
        if self.on:
            self._play()
        else:
            self._sample()
        self.refresh()

    def _sample(self):
        """A preview that only this window shows."""
        self.sample, self.begun = self._make() if self.live else None, time.monotonic()

    def _play(self):
        if self.player:
            self.player.stop()
        self.problem, self.sample, self.last = "", None, None
        self.player = p = self.live.Player(self._make(), self._frame, lambda text: self.failed.emit(p, text))
        p.start()

    def _frame(self, rgb):           # player thread
        self.last = rgb
        if not self.s.busy:          # writing to flash comes first
            self.s.worker.show(rgb)

    def start(self):
        if self.on or not self.live or self.s.status != "ready":
            return
        self.window_.music.stop()    # the keyboard shows one of them at a time
        self._play()
        self.window_.live_changed()

    def stop(self):
        if self.save.isActive():     # quitting must not lose the last change
            self.save.stop()
            self.s.save_settings()
        if self.player:
            self.player.stop()
            self.player = None
            self._sample()
            self.window_.live_changed()

    def toggle(self):
        self.stop() if self.on else self.start()

    def _failed(self, player, text):
        if player is self.player:
            self.stop()
            self.problem = text
            self.window_.live_changed()

    def _tick(self):
        frame = self.last if self.on else self.sample and self.sample.frame(time.monotonic() - self.begun)
        if frame:
            self.board.colors = self.live.to_screen(frame)
            self.board.update()

    # ---- options
    def _build(self):
        for _, w in self.rows:
            w.setParent(None)
            w.deleteLater()
        self.rows = []
        values = self.values()
        for o in self.live.ENGINES[self.key].options:
            if o.kind == "range":
                scale = o.step if o.min % o.step == 0 else 1
                w = Level(o.label, o.max // scale, lambda v, o=o, k=scale: f"{v * k}{o.unit}", o.min // scale)
                w.set(round(values[o.id] / scale))
                w.changed.connect(lambda v, o=o, k=scale: self._set(o.id, v * k))
            elif o.kind == "toggle":
                w = QCheckBox(o.label)
                w.setChecked(values[o.id])
                w.toggled.connect(lambda v, o=o: self._set(o.id, v))
            else:
                if o.kind == "choice":
                    c = QComboBox()
                    for value, text in o.choices:
                        c.addItem(text, value)
                    c.setCurrentIndex(c.findData(values[o.id]))
                    c.setAccessibleName(o.label)
                    c.activated.connect(lambda _, c=c, o=o: self._set(o.id, c.currentData()))
                else:
                    c = ColorButton(self.s, o.label)
                    c.set(values[o.id])
                    c.changed.connect(lambda v, o=o: self._set(o.id, list(v)))
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 0, 0, 0)
                n = label(o.label)
                n.setMinimumWidth(90)
                h.addWidget(n)
                h.addWidget(c)
                h.addStretch(1)
            self.rows.append((o, w))
        self._place()

    def _place(self):
        """Two columns of the options that count now."""
        values = self.values()
        while self.grid.count():
            self.grid.takeAt(0)
        shown = [w for o, w in self.rows if not o.when or values[o.when[0]] in o.when[1]]
        half = (len(shown) + 1) // 2
        for n, w in enumerate(shown):
            self.grid.addWidget(w, n % half, n // half)
        for _, w in self.rows:
            w.setVisible(w in shown)

    def _set(self, option, value):
        self.s.settings["live_options"].setdefault(self.key, {})[option] = value
        self.save.start()
        for e in (self.player and self.player.engine, self.sample):
            if e:
                e.set(option, value)
        self._place()

    # ---- display
    def showEvent(self, e):
        super().showEvent(e)
        self.tick.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.tick.stop()

    def refresh(self):
        on, ready = self.on, self.s.status == "ready"
        if self.live:
            cls = self.live.ENGINES[self.key]
            self.name.setText(cls.name)
            self.about.setText(cls.description)
        self.switch.setText("Stop" if on else "Start")
        self.switch.setEnabled(on or bool(self.live and ready))
        self.note.setText(self.problem or (
            "This is a preview. Press Start to show it on the keyboard." if not on else
            "On the keyboard now. Nothing is stored." if ready else
            "Shown here only, until the keyboard is connected again."))
        role = "bad" if self.problem else "dim"
        if self.note.property("role") != role:
            self.note.setProperty("role", role)
            self.note.style().unpolish(self.note)
            self.note.style().polish(self.note)
