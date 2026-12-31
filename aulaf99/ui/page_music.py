"""Music mode."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QListWidget, QProgressBar, QVBoxLayout, QWidget

from .. import core
from .board import Board
from .common import ColorPanel, Level, button, label, panel, quiet, row


class MusicPage(QWidget):
    title = "Music"
    failed = Signal(str)     # crosses from the engine's thread

    def __init__(self, session, window):
        super().__init__()
        self.s, self.window_ = session, window
        self.engine, self.module, self.problem, self.last = None, None, "", None
        try:
            from .. import music
            self.module = music
        except Exception as e:       # absent, or numpy is missing
            self.problem = f"Music mode is not available ({e})."
        self.failed.connect(self._failed)
        o = self.o = session.settings["music"]
        self.board = Board(name="Live picture")
        self.list = QListWidget()
        self.list.setAccessibleName("Music effect")
        self.list.addItems(self.module.EFFECTS if self.module else [])
        self.list.setFixedWidth(250)
        self.list.currentRowChanged.connect(lambda i: self._set(effect=i))
        self.switch = button("Start music mode", self.toggle, "main")
        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        self.meter.setFixedHeight(10)
        self.meter.setAccessibleName("Sound level")
        self.colorful = QCheckBox("Colourful (many colours)")
        self.colorful.toggled.connect(lambda v: self._set(colorful=v))
        self.panel = ColorPanel(session)
        self.panel.changed.connect(lambda c: self._set(color=list(c), colorful=False))
        self.gain = Level("Gain", 50, lambda v: f"{v / 10:.1f}", 1)
        self.gain.changed.connect(lambda v: self._set(gain=v / 10))
        self.smooth = Level("Smoothing", 10)
        self.smooth.changed.connect(lambda v: self._set(smooth=v))
        self.note = label("Follows the sound this computer plays. Nothing is stored.", "dim")
        self.error = label("", "bad", wrap=True)
        box, b = panel()
        b.addLayout(row(self.switch, label("Level", "dim"), self.meter, stretch=False))
        b.addLayout(row(self.gain, self.smooth, stretch=False))
        line = row(self.colorful, self.note, stretch=False)
        line.addWidget(self.error, 1)       # in place of the note: there is no room for one more row
        b.addLayout(line)
        b.addWidget(self.panel, 1)
        low = QHBoxLayout()
        low.setSpacing(12)
        low.addWidget(self.list)
        low.addWidget(box, 1)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addWidget(self.board)
        v.addLayout(low, 1)
        self.save = QTimer(self, singleShot=True, interval=600)
        self.save.timeout.connect(session.save_settings)
        self.tick = QTimer(self, interval=50)
        self.tick.timeout.connect(self._tick)
        quiet(self.list, self.list.setCurrentRow, o["effect"])

    @property
    def on(self):
        return bool(self.engine and self.engine.running)

    def _set(self, **kw):
        self.o.update(kw)
        self._push()
        self.save.start()
        self.refresh()

    def _push(self):
        if self.engine:
            self.engine.effect, self.engine.colorful = self.o["effect"], self.o["colorful"]
            self.engine.color, self.engine.gain = tuple(self.o["color"]), float(self.o["gain"])
            self.engine.smooth = self.o["smooth"]

    def _frame(self, rgb):           # engine thread
        self.last = rgb
        if not self.s.busy:          # writing to flash comes first
            self.s.worker.show(rgb)

    def start(self):
        if self.on or not self.module or self.s.status != "ready":
            return
        self.window_.live.stop()     # the keyboard shows one of them at a time
        self.problem = ""
        try:
            self.engine = self.module.MusicEngine(self._frame, self.failed.emit)
            self._push()
            self.engine.start()
        except Exception as e:
            self.engine, self.problem = None, f"Music mode did not start: {e}"
        self.tick.start()
        self.window_.music_changed()

    def stop(self):
        if self.save.isActive():     # quitting must not lose the last change
            self.save.stop()
            self.s.save_settings()
        if self.engine:
            self.engine.stop()
            self.engine = None
            self.last = None
            self.window_.music_changed()

    def toggle(self):
        self.stop() if self.on else self.start()

    def _failed(self, text):
        self.problem = str(text)
        self.refresh()

    def _tick(self):
        if not self.on:
            self.tick.stop()
            self.meter.setValue(0)
            self.window_.music_changed()
            return
        if self.isVisible():
            self.meter.setValue(int(100 * min(1, max(0, self.engine.level))))
            if self.last:
                self.board.colors = {k.slot: tuple(int(c) for c in self.last[k.slot]) for k in core.KEYS}
                self.board.update()

    def refresh(self):
        on = self.on
        self.switch.setText("Stop music mode" if on else "Start music mode")
        self.switch.setEnabled(on or bool(self.module and self.s.status == "ready"))
        for w in (self.list, self.colorful, self.panel, self.gain, self.smooth):
            w.setEnabled(bool(self.module))
        quiet(self.colorful, self.colorful.setChecked, self.o["colorful"])
        self.panel.set(self.o["color"])
        self.gain.set(round(self.o["gain"] * 10))
        self.smooth.set(self.o["smooth"])
        self.error.setText(self.problem if len(self.problem) < 100 else self.problem[:99] + "…")
        self.error.setToolTip(self.problem)
        self.error.setVisible(bool(self.problem))
        self.note.setVisible(not self.problem)
        if not on:
            self.board.colors = {}
            self.board.update()
