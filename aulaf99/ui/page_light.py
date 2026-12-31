"""Lighting and Custom colours."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from .. import core
from .board import W, Board
from .common import PRESETS, ColorPanel, Level, Swatch, button, label, panel, quiet, row


def picture(session):
    """A still impression of the chosen effect: {slot: rgb}."""
    e = session.effect
    if e == 0:
        return {}
    if e == core.PER_KEY:
        level = session.cfg("perkey_brightness")
        return {s: tuple(c * level // 4 for c in rgb) for s, rgb in session.colors().items()}
    if e not in core.EFFECTS:
        return {}
    st = session.effect_state(e)
    if core.EFFECTS[e][2] and not st.colorful:
        return {k.slot: tuple(c * st.brightness // 4 for c in st.rgb) for k in core.KEYS}
    return {k.slot: QColor.fromHsvF((k.x + k.y) / (W + 6), .85, st.brightness / 4).getRgb()[:3] for k in core.KEYS}


class LightPage(QWidget):
    title = "Lighting"

    def __init__(self, session, _window):
        super().__init__()
        self.s = session
        self.board = Board(name="Preview of the lighting")
        self.list = QListWidget()
        self.list.setAccessibleName("Effect")
        for e in [*(e for e in core.EFFECTS if e), 0]:
            it = QListWidgetItem(core.EFFECTS[e][0])
            it.setData(Qt.ItemDataRole.UserRole, e)
            self.list.addItem(it)
        self.list.currentItemChanged.connect(lambda it, _: it and session.set_effect(it.data(Qt.ItemDataRole.UserRole)))
        self.list.setFixedWidth(172)
        self.name = label("", "head")
        self.bright = Level("Brightness", 4)
        self.speed = Level("Speed", 4)
        self.colorful = QCheckBox("Colourful (many colours)")
        self.panel = ColorPanel(session)
        self.note = label("", "dim", wrap=True)
        self.bright.changed.connect(lambda v: self._edit(brightness=v))
        self.speed.changed.connect(lambda v: self._edit(speed=v))
        self.colorful.toggled.connect(lambda v: self._edit(colorful=v))
        self.panel.changed.connect(lambda c: self._edit(rgb=c, colorful=False))
        mid, m = panel()
        m.addWidget(self.name)
        m.addWidget(self.bright)
        m.addWidget(self.speed)
        m.addWidget(self.colorful)
        m.addWidget(self.panel, 1)
        m.addWidget(self.note)

        bar, b = panel("Light bar")
        self.strip_mode, self.strip_colors = QComboBox(), []
        self.strip_mode.addItems(core.STRIP_MODES.values())
        self.strip_mode.setAccessibleName("Light bar effect")
        colors = QHBoxLayout()
        colors.setSpacing(0)
        for i, name in enumerate(core.STRIP_COLORS):        # the keyboard has these seven for the bar
            w = Swatch(name)
            w.rgb = dict(PRESETS)[name]
            w.clicked.connect(lambda _=0, i=i: self._strip_color(i))
            self.strip_colors.append(w)
            colors.addWidget(w)
        colors.addStretch(1)
        self.strip_bright, self.strip_speed = Level("Brightness", 4), Level("Speed", 2)
        self.strip_mode.activated.connect(lambda i: session.set_cfg(strip_mode=i))
        self.strip_bright.changed.connect(lambda v: session.set_cfg(strip_brightness=v))
        self.strip_speed.changed.connect(lambda v: session.set_cfg(strip_speed=v))
        for x in (label("Effect", "dim"), self.strip_mode, label("Colour", "dim"), colors, self.strip_bright,
                  self.strip_speed):
            b.addLayout(x) if x is colors else b.addWidget(x)
        self.strip_hint = label("Stuck on green? That is the battery display. Press Fn + right Shift to leave it.",
                                "dim", wrap=True)
        b.addWidget(self.strip_hint)
        b.addStretch(1)
        bar.setFixedWidth(212)

        low = QHBoxLayout()
        low.setSpacing(12)
        low.addWidget(self.list)
        low.addWidget(mid, 1)
        low.addWidget(bar)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addWidget(self.board)
        v.addLayout(low, 1)

    def _edit(self, **kw):
        e = self.s.effect
        if e in core.EFFECTS and e not in (0, core.PER_KEY):
            st = self.s.effect_state(e)
            for k, v in kw.items():
                setattr(st, k, v)
            self.s.set_effect(e, st)

    def _strip_color(self, i):
        mode = self.s.cfg("strip_mode")     # off and colour cycle show no chosen colour, so go to steady
        self.s.set_cfg(strip_color=i, strip_mode=mode if mode in (1, 3, 4) else 3,
                       strip_brightness=self.s.cfg("strip_brightness") or 4)      # at 0 the colour would not show

    def refresh(self):
        s, e = self.s, self.s.effect
        name, has_speed, has_color = core.EFFECTS.get(e, ("Another effect", 0, 0))
        real = e in core.EFFECTS and e not in (0, core.PER_KEY)
        with_item = next((self.list.item(i) for i in range(self.list.count())
                          if self.list.item(i).data(Qt.ItemDataRole.UserRole) == e), None)
        quiet(self.list, self.list.setCurrentItem, with_item)
        self.name.setText(name)
        self.bright.setEnabled(real)
        self.speed.setEnabled(bool(has_speed))
        self.colorful.setEnabled(bool(has_color))
        self.panel.setEnabled(bool(has_color))
        if real:
            st = s.effect_state(e)
            self.bright.set(st.brightness)
            self.speed.set(st.speed)
            quiet(self.colorful, self.colorful.setChecked, st.colorful or not has_color)
            self.panel.set(st.rgb)
        self.note.setText({0: "The key lights are off.",
                           core.PER_KEY: "Set each key's colour and the brightness on the Custom colours page."}.get(
            e, "" if has_color else "This effect uses its own colours."))
        self.note.setVisible(bool(self.note.text()))
        self.board.colors = picture(s)
        self.board.update()
        mode = s.cfg("strip_mode")
        quiet(self.strip_mode, self.strip_mode.setCurrentIndex, mode if mode < self.strip_mode.count() else -1)
        for i, w in enumerate(self.strip_colors):
            w.chosen = mode in (1, 3, 4) and s.cfg("strip_color") == i
            w.setAccessibleName(f"Light bar colour {core.STRIP_COLORS[i]}" + (", chosen" if w.chosen else ""))
            w.update()
        self.strip_bright.set(s.cfg("strip_brightness"))
        self.strip_speed.set(s.cfg("strip_speed"))
        self.strip_bright.setEnabled(mode != 0)
        self.strip_speed.setEnabled(mode in (1, 2, 4))


class ColorsPage(QWidget):
    title = "Custom colours"

    def __init__(self, session, window):
        super().__init__()
        self.s, self.window_ = session, window
        self.board = Board("many", "Keys to paint")
        self.board.selected_changed.connect(self._count)
        self.panel = ColorPanel(session)
        self.paint = button("Paint selected keys", self._paint, "main")
        self.fill = button("Paint all keys", lambda: self._set(core.KEYS, self.panel.rgb))
        self.erase = button("Clear selected", lambda: self._set(self._chosen(), (0, 0, 0)))
        self.clear = button("Clear all", lambda: self._set(core.KEYS, (0, 0, 0)))
        self.all = button("Select all", lambda: self.board.set_selected(k.slot for k in core.KEYS))
        self.pick = button("Take colour from key", self._take)
        self.count = label("", "dim")
        self.bright = Level("Brightness", 4)
        self.bright.changed.connect(lambda v: session.set_cfg(perkey_brightness=v))
        self.live = QCheckBox("Show on the keyboard while I edit")
        self.live.setToolTip("Sends a live picture only; nothing is stored until you press Apply.")
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self._send)
        self.live.toggled.connect(lambda _: self._preview())
        self.state = label("", "warn")
        self.state.setToolTip("Painting switches to custom colours.")
        self.use = button("Use custom colours", lambda: session.set_effect(core.PER_KEY))
        a, av = panel("Colour")
        av.addWidget(self.panel, 1)
        b, bv = panel("Keys")
        bv.setSpacing(5)
        bv.addWidget(label("Click a key, drag over several, or Ctrl-click to add.", "dim", wrap=True))
        bv.addWidget(self.count)
        bv.addLayout(row(self.paint, self.erase))
        bv.addLayout(row(self.fill, self.clear))
        bv.addLayout(row(self.all, self.pick))
        bv.addWidget(self.bright)
        bv.addWidget(self.live)
        bv.addLayout(row(self.use, self.state))
        bv.addStretch(1)
        b.setFixedWidth(360)
        low = QHBoxLayout()
        low.setSpacing(12)
        low.addWidget(a, 1)
        low.addWidget(b)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addWidget(self.board)
        v.addLayout(low, 1)
        self._count()

    def _chosen(self):
        return [k for k in core.KEYS if k.slot in self.board.selected]

    def _count(self):
        n = len(self.board.selected)
        self.count.setText(f"{n} key{'s' * (n != 1)} selected" if n else "No keys selected")
        self.paint.setEnabled(bool(n))
        self.erase.setEnabled(bool(n))
        self.pick.setEnabled(n == 1)

    def _set(self, keys, rgb):
        self.s.set_colors({k.slot: rgb for k in keys})

    def _paint(self):
        self._set(self._chosen(), self.panel.rgb)

    def _take(self):
        self.panel.set(self.s.colors()[self._chosen()[0].slot])

    def _preview(self):
        on = self.live.isChecked() and self.isVisible() and self.s.can_write and not self.window_.streaming()
        self.timer.start() if on else self.timer.stop()

    def _send(self):
        colors, level = self.s.colors(), self.s.cfg("perkey_brightness")
        self.s.worker.show([tuple(c * level // 4 for c in colors.get(i, (0, 0, 0))) for i in range(126)])

    def showEvent(self, e):
        super().showEvent(e)
        self._preview()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()

    def refresh(self):
        self.board.colors = self.s.colors()
        self.board.update()
        self.panel.set(self.panel.rgb)
        self.bright.set(self.s.cfg("perkey_brightness"))
        other = self.s.effect != core.PER_KEY
        self.state.setText("Another effect is active." if other else "")
        self.state.setVisible(other)
        self.use.setVisible(other)
        self.live.setEnabled(not self.window_.streaming())
        self._preview()
