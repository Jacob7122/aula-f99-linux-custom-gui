"""Small widgets and dialogs used by several pages."""
import os, re

from PySide6.QtCore import QPoint, QRectF, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget)

from .theme import ACCENT, LINE

PRESETS = [("Red", (255, 0, 0)), ("Orange", (255, 128, 0)), ("Yellow", (255, 255, 0)), ("Green", (0, 255, 0)),
           ("Blue", (0, 0, 255)), ("Cyan", (0, 255, 255)), ("Magenta", (255, 0, 255)), ("White", (255, 255, 255))]


# ---------------------------------------------------------------- dialogs (one place, so tests can replace them)
def ask(parent, title, text, ok):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    yes = box.addButton(ok, QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole))
    box.exec()
    return box.clickedButton() is yes


def prompt(parent, title, label, text=""):
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.EchoMode.Normal, text)
    return text.strip() if ok and text.strip() else None


def open_file(parent, title):
    return QFileDialog.getOpenFileName(parent, title, "", "JSON files (*.json);;All files (*)")[0]


def save_file(parent, title, name):
    path = QFileDialog.getSaveFileName(parent, title, name, "JSON files (*.json)")[0]
    if path and not path.endswith(".json"):
        path += ".json"         # the dialog did not ask about this name
        if os.path.exists(path) and not ask(parent, title, f"Replace the file “{os.path.basename(path)}”?", "Replace"):
            return ""
    return path


# ---------------------------------------------------------------- helpers
def label(text, role=None, wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        w.setProperty("role", role)
    w.setWordWrap(wrap)
    return w


def button(text, slot=None, role=None, tip=None, checkable=False):
    b = QPushButton(text)
    b.setCheckable(checkable)
    if role:
        b.setProperty("role", role)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    if slot:
        b.clicked.connect(lambda *_: slot())
    return b


def panel(title=None):
    f = QFrame()
    f.setProperty("role", "panel")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 12)
    v.setSpacing(8)
    if title:
        v.addWidget(label(title, "head"))
    return f, v


def row(*items, stretch=True):
    h = QHBoxLayout()
    h.setSpacing(8)
    for i in items:
        h.addLayout(i) if isinstance(i, QHBoxLayout) else h.addWidget(i)
    if stretch:
        h.addStretch(1)
    return h


def quiet(widget, fn, *args):
    """Call a setter without its change signal."""
    with QSignalBlocker(widget):
        fn(*args)


class Level(QWidget):
    """A labelled slider with its value."""
    changed = Signal(int)

    def __init__(self, text, top, show=str, low=0):
        super().__init__()
        self.show_ = show
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(low, top)
        self.slider.setPageStep(1)
        self.slider.setAccessibleName(text)
        self.value_ = QLabel(show(low))
        self.value_.setMinimumWidth(44)
        name = QLabel(text)
        name.setMinimumWidth(74)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        for w in (name, self.slider, self.value_):
            h.addWidget(w)
        self.slider.valueChanged.connect(self._moved)

    def _moved(self, v):
        self.value_.setText(self.show_(v))
        self.changed.emit(v)

    def set(self, v):
        quiet(self.slider, self.slider.setValue, v)
        self.value_.setText(self.show_(self.slider.value()))


class HueField(QWidget):
    """Saturation and value square with a hue strip."""
    picked = Signal(QColor)

    def __init__(self):
        super().__init__()
        self.h, self.s, self.v = 0.0, 1.0, 1.0
        self.part = None
        self.setMinimumSize(150, 96)
        self.setMaximumSize(360, 230)

    def sizeHint(self):
        return QSize(190, 130)

    def set(self, c):
        if self.part:
            return
        if c.hsvHueF() >= 0:
            self.h = c.hsvHueF()
        self.s, self.v = c.hsvSaturationF(), c.valueF()
        self.update()

    def _areas(self):
        return QRectF(1, 1, self.width() - 26, self.height() - 2), QRectF(self.width() - 17, 1, 16, self.height() - 2)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.3)
        box, strip = self._areas()
        g = QLinearGradient(box.topLeft(), box.topRight())
        g.setColorAt(0, QColor("white"))
        g.setColorAt(1, QColor.fromHsvF(min(self.h, .9999), 1, 1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(box, 5, 5)
        g = QLinearGradient(box.topLeft(), box.bottomLeft())
        g.setColorAt(0, QColor(0, 0, 0, 0))
        g.setColorAt(1, QColor(0, 0, 0))
        p.setBrush(g)
        p.drawRoundedRect(box, 5, 5)
        g = QLinearGradient(strip.topLeft(), strip.bottomLeft())
        for i in range(7):
            g.setColorAt(i / 6, QColor.fromHsvF(i / 6 % 1, 1, 1))
        p.setBrush(g)
        p.drawRoundedRect(strip, 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        dot = QRectF(box.left() + self.s * box.width() - 6, box.top() + (1 - self.v) * box.height() - 6, 12, 12)
        bar = QRectF(strip.left() - 1, strip.top() + self.h * strip.height() - 3, strip.width() + 2, 6)
        for color, width in (("#000000", 3), ("#ffffff", 1.5)):
            p.setPen(QPen(QColor(color), width))
            p.drawEllipse(dot)
            p.drawRoundedRect(bar, 2, 2)
        p.end()

    def mousePressEvent(self, e):
        self.part = "hue" if e.position().x() > self.width() - 21 else "box"
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if not self.part:
            return
        box, _ = self._areas()
        x = min(1, max(0, (e.position().x() - box.left()) / box.width()))
        y = min(1, max(0, (e.position().y() - box.top()) / box.height()))
        if self.part == "hue":
            self.h = y
        else:
            self.s, self.v = x, 1 - y
        self.update()
        self.picked.emit(QColor.fromHsvF(self.h % 1, self.s, self.v))

    def mouseReleaseEvent(self, _):
        self.part = None


class Swatch(QPushButton):
    def __init__(self, tip=""):
        super().__init__()
        self.rgb, self.chosen = None, False
        self.setFixedSize(26, 26)
        self.setToolTip(tip)
        self.setAccessibleName(tip or "Empty colour")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.3)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        p.setPen(QPen(QColor(ACCENT), 2) if self.hasFocus() else QPen(QColor(LINE), 1))
        p.setBrush(QColor(*self.rgb) if self.rgb else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 5, 5)
        if self.chosen:                  # a dark dot with a light edge shows on every colour
            p.setPen(QPen(QColor("#ffffff"), 1.5))
            p.setBrush(QColor("#14161a"))
            p.drawEllipse(r.center(), 4, 4)
        p.end()


class ColorPanel(QWidget):
    """Picker, hex, RGB, presets and the saved colours (shared through the session settings)."""
    changed = Signal(tuple)

    def __init__(self, session):
        super().__init__()
        self.session, self.rgb = session, (255, 0, 0)
        self.setMinimumHeight(148)       # below this the swatches would overlap
        self.field = HueField()
        self.field.picked.connect(lambda c: self._pick((c.red(), c.green(), c.blue())))
        self.hex = QLineEdit()
        self.hex.setMaxLength(7)
        self.hex.setAccessibleName("Hex colour")
        self.hex.setFixedWidth(82)
        self.hex.editingFinished.connect(self._hex)
        self.hex.textEdited.connect(self._typed)
        self.spins = []
        form = QGridLayout()
        form.setSpacing(5)
        form.addWidget(label("Hex", "dim"), 0, 0)
        form.addWidget(self.hex, 0, 1)
        for i, n in enumerate(("Red", "Green", "Blue")):
            s = QSpinBox()
            s.setRange(0, 255)
            s.setFixedWidth(82)
            s.setAccessibleName(n)
            s.valueChanged.connect(lambda _: self._pick(tuple(x.value() for x in self.spins)))
            self.spins.append(s)
            form.addWidget(label(n, "dim"), i + 1, 0)
            form.addWidget(s, i + 1, 1)
        form.setRowStretch(4, 1)
        grid = QGridLayout()
        grid.setSpacing(3)
        for i, (n, rgb) in enumerate(PRESETS):
            b = Swatch(n)
            b.rgb = rgb
            b.clicked.connect(lambda _=0, c=rgb: self._pick(c))
            grid.addWidget(b, i // 4, i % 4)
        self.own = []
        for i in range(10):
            b = Swatch()
            b.clicked.connect(lambda _=0, b=b: b.rgb and self._pick(b.rgb))
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _, i=i: self._forget(i))
            self.own.append(b)
        mine = QGridLayout()
        mine.setSpacing(3)
        for i, b in enumerate(self.own):
            mine.addWidget(b, i // 5, i % 5)
        self.add = button("Save colour", self._remember, tip="Keep this colour in the row above")
        side = QVBoxLayout()
        side.setSpacing(4)
        for x in (grid, mine):
            line = QHBoxLayout()
            line.addLayout(x)
            line.addStretch(1)
            side.addLayout(line)
        side.addWidget(self.add)
        side.addStretch(1)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        left = QVBoxLayout()
        left.addWidget(self.field, 100)
        left.addStretch(1)
        h.addLayout(left, 10)
        h.addLayout(form)
        h.addLayout(side)
        h.addStretch(1)
        self.set(self.rgb)

    def set(self, rgb):
        self.rgb = tuple(rgb)
        c = QColor(*self.rgb)
        self.field.set(c)
        if not self.hex.hasFocus():
            quiet(self.hex, self.hex.setText, c.name().upper())
        for s, v in zip(self.spins, self.rgb):
            quiet(s, s.setValue, v)
        for i, b in enumerate(self.own):
            saved = self.session.settings["swatches"]
            b.rgb = tuple(saved[i]) if i < len(saved) else None
            b.setToolTip(f"{QColor(*b.rgb).name().upper()} (right-click to remove)" if b.rgb else "Empty")
            b.setAccessibleName(f"Saved colour {QColor(*b.rgb).name().upper()}" if b.rgb else "Empty colour")
            b.update()

    def _pick(self, rgb):
        self.set(rgb)
        quiet(self.hex, self.hex.setText, QColor(*self.rgb).name().upper())
        self.changed.emit(self.rgb)

    def _typed(self, text):
        """A whole colour counts at once, so that Ctrl+S cannot store the old one."""
        if re.fullmatch("#?[0-9a-fA-F]{6}", text):
            self.set(QColor("#" + text.lstrip("#")).getRgb()[:3])
            self.changed.emit(self.rgb)

    def _hex(self):
        c = QColor("#" + self.hex.text().strip().lstrip("#"))
        if c.isValid() and (c.red(), c.green(), c.blue()) != self.rgb:
            self._pick((c.red(), c.green(), c.blue()))
        else:
            self.hex.setText(QColor(*self.rgb).name().upper())

    def _remember(self):
        s = self.session.settings["swatches"]
        if list(self.rgb) not in s:
            self.session.settings["swatches"] = (s + [list(self.rgb)])[-10:]
            self.session.save_settings()
        self.set(self.rgb)

    def _forget(self, i):
        s = self.session.settings["swatches"]
        if i < len(s):
            del s[i]
            self.session.save_settings()
            self.set(self.rgb)


class ColorButton(Swatch):
    """A colour that opens the picker when clicked."""
    changed = Signal(tuple)

    def __init__(self, session, name):
        super().__init__(name)
        self.setFixedSize(46, 26)
        self.session = session
        self.clicked.connect(lambda _: self.open())

    def set(self, rgb):
        self.rgb = tuple(rgb)
        self.update()

    def open(self):
        self.pop = QFrame(self, Qt.WindowType.Popup)
        self.pop.setProperty("role", "panel")
        self.pop.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        v = QVBoxLayout(self.pop)
        self.panel = ColorPanel(self.session)
        self.panel.set(self.rgb)
        self.panel.changed.connect(self._changed)
        v.addWidget(self.panel)
        self.pop.adjustSize()
        at = self.mapToGlobal(QPoint(0, self.height() + 4))
        room = self.screen().availableGeometry()
        at.setX(max(room.left(), min(at.x(), room.right() - self.pop.width())))
        if at.y() + self.pop.height() > room.bottom():
            at.setY(self.mapToGlobal(QPoint(0, 0)).y() - self.pop.height() - 4)
        self.pop.move(at)
        self.pop.show()
        self.panel.hex.setFocus()

    def _changed(self, rgb):
        self.set(rgb)
        self.changed.emit(rgb)
