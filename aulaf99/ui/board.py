"""The drawn keyboard."""
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from .. import core
from .theme import ACCENT, DIM, LINE, PANEL, RAISED, TEXT

W = max(k.x + k.w for k in core.KEYS)
H = max(k.y + k.h for k in core.KEYS)
PAD = 10


class Board(QWidget):
    """mode: "none" (picture only), "one" key, or "many" (drag and ctrl-click)."""
    selected_changed = Signal()

    def __init__(self, mode="none", name="Keyboard"):
        super().__init__()
        self.mode = mode
        self.colors = {}        # slot -> (r, g, b)
        self.notes = {}         # slot -> small text under the legend
        self.marked = set()     # slots with a change mark
        self.locked = set()     # slots that cannot be edited
        self.selected = set()   # slots
        self.cursor = core.KEYS[0]
        self.drag = None
        self.before, self.hit = set(), set()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMouseTracking(True)
        self.setAccessibleName(name)
        if mode != "none":
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def sizeHint(self):
        return QSize(860, 300)

    def minimumSizeHint(self):
        return QSize(700, 250)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return min(420, int((w - 2 * PAD) / W * H) + 2 * PAD)

    def geometry_(self):
        s = min((self.width() - 2 * PAD) / W, (self.height() - 2 * PAD) / H)
        return s, (self.width() - s * W) / 2, (self.height() - s * H) / 2

    def key_rect(self, k):
        s, ox, oy = self.geometry_()
        return QRectF(ox + k.x * s, oy + k.y * s, k.w * s, k.h * s).adjusted(1, 1, -1, -1)

    def key_at(self, pos):
        return next((k for k in core.KEYS if self.key_rect(k).contains(QPointF(pos))), None)

    def set_selected(self, slots):
        slots = set(slots)
        if slots != self.selected:
            self.selected = slots
            self.selected_changed.emit()
        self.update()

    # ---- painting
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PANEL))
        s, ox, oy = self.geometry_()
        p.drawRoundedRect(QRectF(ox - PAD, oy - PAD, s * W + 2 * PAD, s * H + 2 * PAD), 10, 10)
        if not self.isEnabled():
            p.setOpacity(.5)
        big, small = QFont(self.font()), QFont(self.font())
        big.setPixelSize(max(9, int(s * .27)))
        small.setPixelSize(max(8, int(s * .205)))
        for k in core.KEYS:
            r = self.key_rect(k)
            rgb = self.colors.get(k.slot)
            lit = rgb is not None and any(rgb)
            sel = k.slot in self.selected
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(*rgb) if lit else QColor(LINE))
            p.drawRoundedRect(r, 5, 5)
            cap = r.adjusted(2, 2, -2, -4) if lit else r.adjusted(1, 1, -1, -2)
            p.setBrush(QColor("#4a3b22" if sel else "#1a1c20" if k.slot in self.locked else "#23262d" if lit else RAISED))
            p.drawRoundedRect(cap, 4, 4)
            ink = QColor(TEXT)
            if lit:
                c = QColor(*rgb)
                ink = QColor.fromHslF(max(0, c.hslHueF()), c.hslSaturationF(), max(.72, c.lightnessF()))
            if k.slot in self.locked:
                ink = QColor("#6a6e78")
            note = self.notes.get(k.slot)
            p.setPen(ink)
            p.setFont(big)
            inner = cap.adjusted(3, 2, -2, -1)
            align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
            if note:
                fm = p.fontMetrics()
                p.drawText(inner, align, fm.elidedText(k.label, Qt.TextElideMode.ElideRight, int(inner.width())))
                p.setFont(small)
                p.setPen(QColor(ACCENT if k.slot in self.marked else DIM))
                self._note(p, inner.adjusted(0, fm.height() - 1, 1, 1), note)
            else:
                p.drawText(inner, Qt.AlignmentFlag.AlignCenter, k.label)
            if k.slot in self.marked:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(ACCENT))
                p.drawEllipse(QPointF(cap.right() - 5, cap.top() + 5), 2.6, 2.6)
            focus = self.mode != "none" and self.hasFocus() and k is self.cursor
            if sel or focus:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor("#ffffff" if focus else ACCENT), 2))
                p.drawRoundedRect(r, 5, 5)
        if self.drag and self.drag[0] != self.drag[1]:
            p.setPen(QPen(QColor(ACCENT), 1))
            p.setBrush(QColor(242, 179, 93, 40))
            p.drawRect(QRectF(*self.drag).normalized())
        p.end()

    def _note(self, p, r, text):
        """Up to two lines; long words are cut."""
        fm, lines, words = p.fontMetrics(), [""], text.split(" ")
        for w in words:
            trial = (lines[-1] + " " + w).strip()
            if fm.horizontalAdvance(trial) <= r.width() or not lines[-1]:
                lines[-1] = trial
            else:
                lines.append(w)
        room = max(1, int((r.height() + 3) / (fm.height() - 2)))
        if len(lines) > room:
            lines = lines[:room - 1] + [" ".join(lines[room - 1:])]
        for i, line in enumerate(lines):
            p.drawText(QPointF(r.left(), r.top() + fm.ascent() + i * (fm.height() - 2)),
                       fm.elidedText(line, Qt.TextElideMode.ElideRight, int(r.width())))

    # ---- mouse
    def mousePressEvent(self, e):
        if self.mode == "none" or e.button() != Qt.MouseButton.LeftButton:
            return
        k = self.key_at(e.position())
        if k:
            self.cursor = k
        if self.mode == "one":
            if k:
                self.set_selected({k.slot})
            return
        ctrl = bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier)
        self.before = set(self.selected) if ctrl else set()
        self.drag = [e.position(), e.position()]
        self.hit = {k.slot} if k else set()
        self.set_selected(self.before ^ self.hit)

    def mouseMoveEvent(self, e):
        if not self.drag:
            return
        self.drag[1] = e.position()
        box = QRectF(*self.drag).normalized().adjusted(-1, -1, 1, 1)
        if box.width() + box.height() > 6:
            over = {k.slot for k in core.KEYS if self.key_rect(k).intersects(box)}
            # still on the key where it began: a click with an unsteady hand
            self.set_selected(self.before ^ over if over == self.hit else self.before | over)

    def mouseReleaseEvent(self, _):
        self.drag = None
        self.update()

    def event(self, e):
        if e.type() == QEvent.Type.ToolTip:
            k = self.key_at(e.pos())
            note = k and self.notes.get(k.slot)
            QToolTip.showText(e.globalPos(), f"{k.id}: {note}" if note else "", self)
            return True
        return super().event(e)

    # ---- keyboard
    def keyPressEvent(self, e):
        step = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if self.mode == "none":
            return super().keyPressEvent(e)
        if e.key() in step:
            dx, dy = step[e.key()]
            a = self.key_rect(self.cursor).center()
            best = None
            for k in core.KEYS:
                d = self.key_rect(k).center() - a
                along, off = d.x() * dx + d.y() * dy, abs(d.x() * dy) + abs(d.y() * dx)
                if along > 4 and (best is None or along + 3 * off < best[0]):
                    best = (along + 3 * off, k)
            if best:
                self.cursor = best[1]
                if self.mode == "one":
                    self.set_selected({self.cursor.slot})
        elif e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.set_selected({self.cursor.slot} if self.mode == "one" else self.selected ^ {self.cursor.slot})
        elif e.key() == Qt.Key.Key_A and e.modifiers() & Qt.KeyboardModifier.ControlModifier and self.mode == "many":
            self.set_selected(k.slot for k in core.KEYS)
        elif e.key() == Qt.Key.Key_Escape and self.selected:
            self.set_selected(())
        else:
            return super().keyPressEvent(e)
        self.update()

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()
