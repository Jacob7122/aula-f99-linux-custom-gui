"""Colours, style sheet and the drawn app icon."""
import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPen, QPixmap, QPolygonF

BG, PANEL, RAISED, LINE = "#16181c", "#1e2127", "#2a2e36", "#3a3f4a"
TEXT, DIM, ACCENT, INK = "#e9e7e2", "#a3a7b0", "#f2b35d", "#1b1408"
BAD, GOOD = "#f0796b", "#7fcf9a"

QSS = f"""
* {{ font-size: 13px; }}
QWidget {{ color: {TEXT}; }}
QMainWindow, QDialog, QMessageBox {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 20px; font-weight: 600; }}
QLabel[role="head"] {{ font-size: 14px; font-weight: 600; }}
QLabel[role="dim"] {{ color: {DIM}; }}
QLabel[role="bad"] {{ color: {BAD}; }}
QLabel[role="warn"] {{ color: {ACCENT}; }}
QFrame[role="panel"] {{ background: {PANEL}; border-radius: 8px; }}
QFrame[role="banner"] {{ background: #3a2c17; border-radius: 8px; }}
QFrame[role="record"] {{ background: {BG}; border: 2px dashed {LINE}; border-radius: 8px; }}
QFrame[role="record"]:focus {{ border-color: {ACCENT}; }}
QFrame[role="record"][on="true"] {{ border: 2px solid {BAD}; }}
QPushButton, QToolButton {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; padding: 5px 12px; }}
QPushButton:hover, QToolButton:hover {{ background: #343943; }}
QPushButton:pressed {{ background: {LINE}; }}
QPushButton:focus, QToolButton:focus {{ border: 1px solid {ACCENT}; }}
QPushButton:checked {{ background: #4a3b22; border-color: {ACCENT}; color: #ffe3b8; }}
QPushButton:disabled, QToolButton:disabled {{ color: #6a6e78; background: {PANEL}; border-color: {RAISED}; }}
QPushButton[role="main"] {{ background: {ACCENT}; color: {INK}; border-color: {ACCENT}; font-weight: 600; }}
QPushButton[role="main"]:hover {{ background: #ffc677; }}
QPushButton[role="main"]:focus {{ border: 2px solid #ffffff; padding: 4px 11px; }}
QPushButton[role="main"]:disabled {{ background: {PANEL}; color: #6a6e78; border-color: {RAISED}; }}
QToolButton::menu-indicator {{ image: none; }}
QLineEdit, QSpinBox, QComboBox {{ background: {BG}; border: 1px solid {LINE}; border-radius: 6px; padding: 4px 8px;
    selection-background-color: {ACCENT}; selection-color: {INK}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: #6a6e78; border-color: {RAISED}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url(@down@); width: 10px; height: 10px; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; background: transparent; width: 16px; }}
QSpinBox::up-arrow {{ image: url(@up@); width: 8px; height: 8px; }}
QSpinBox::down-arrow {{ image: url(@down@); width: 8px; height: 8px; }}
QComboBox QAbstractItemView, QMenu {{ background: {PANEL}; border: 1px solid {LINE};
    selection-background-color: #4a3b22; selection-color: #ffe3b8; }}
QMenu::item {{ padding: 6px 22px; }}
QMenu::item:selected {{ background: #4a3b22; }}
QMenu::item:disabled {{ color: #6a6e78; }}
QListWidget, QTreeWidget, QTableWidget {{ background: {BG}; border: 1px solid {RAISED}; border-radius: 6px;
    outline: none; gridline-color: {RAISED}; }}
QListWidget:focus, QTreeWidget:focus, QTableWidget:focus {{ border-color: {ACCENT}; }}
QListWidget::item, QTreeWidget::item {{ padding: 4px 6px; border-radius: 4px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {RAISED}; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: #4a3b22; color: #ffe3b8; }}
QListWidget:disabled, QTreeWidget:disabled, QTableWidget:disabled {{ color: #6a6e78; }}
QListWidget#nav {{ background: {PANEL}; border: none; border-left: 3px solid transparent; border-radius: 0; font-size: 14px; }}
QListWidget#nav::item {{ padding: 10px 14px; margin: 1px 8px; border-radius: 6px; }}
QListWidget#nav:focus {{ border-color: {PANEL}; border-left-color: {ACCENT}; }}
QListWidget#picks::item {{ background: {RAISED}; margin: 2px; padding: 5px 10px; }}
QListWidget#picks::item:hover {{ background: {LINE}; }}
QListWidget#picks::item:selected {{ background: #4a3b22; }}
QTreeWidget {{ show-decoration-selected: 1; }}
QTableCornerButton::section {{ background: {PANEL}; border: none; }}
QHeaderView::section {{ background: {PANEL}; color: {DIM}; border: none; padding: 5px 8px; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {DIM}; padding: 5px 10px; border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom-color: {ACCENT}; }}
QTabBar::tab:focus {{ color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {TEXT}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::handle:horizontal:focus {{ background: {ACCENT}; border: 2px solid #ffffff; width: 12px; height: 12px; margin: -6px 0; border-radius: 8px; }}
QSlider::sub-page:horizontal:disabled {{ background: {LINE}; }}
QSlider::handle:horizontal:disabled {{ background: #5a5e68; }}
QCheckBox {{ spacing: 8px; padding: 2px; border: 1px solid transparent; border-radius: 4px; }}
QCheckBox:focus {{ border-color: {ACCENT}; }}
QCheckBox:disabled {{ color: #6a6e78; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid #6a6e78; border-radius: 4px; background: {BG}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url(@tick@); }}
QCheckBox::indicator:checked:disabled {{ background: #6a6e78; border-color: #6a6e78; }}
QProgressBar {{ background: {BG}; border: 1px solid {LINE}; border-radius: 5px; height: 10px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 5px; min-height: 24px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 5px; min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px; }}
"""
_dir = None


def _shape(name, points, color, closed):
    pm = QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline(QPolygonF([QPointF(*q) for q in points]))
    p.end()
    path = Path(_dir.name) / f"{name}.png"
    pm.save(str(path))
    return path.as_posix()


def install(app):
    global _dir
    _dir = tempfile.TemporaryDirectory(prefix="aula-f99-")   # style sheets need the arrows as files
    app.setStyle("Fusion")
    pal = QPalette()
    for role, c in ((QPalette.ColorRole.Window, BG), (QPalette.ColorRole.Base, BG), (QPalette.ColorRole.Button, RAISED),
                    (QPalette.ColorRole.Text, TEXT), (QPalette.ColorRole.WindowText, TEXT),
                    (QPalette.ColorRole.ButtonText, TEXT), (QPalette.ColorRole.Highlight, ACCENT),
                    (QPalette.ColorRole.HighlightedText, INK), (QPalette.ColorRole.PlaceholderText, "#7d818b"),
                    (QPalette.ColorRole.ToolTipBase, RAISED), (QPalette.ColorRole.ToolTipText, TEXT),
                    (QPalette.ColorRole.AlternateBase, PANEL)):
        pal.setColor(role, QColor(c))
    app.setPalette(pal)
    qss = QSS
    for name, pts, c in (("down", [(6, 11), (16, 21), (26, 11)], DIM), ("up", [(6, 21), (16, 11), (26, 21)], DIM),
                         ("tick", [(6, 17), (13, 24), (26, 9)], INK)):
        qss = qss.replace(f"@{name}@", _shape(name, pts, c, False))
    app.setStyleSheet(qss)
    app.setWindowIcon(icon())


def icon(on=True):
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(RAISED))
    p.drawRoundedRect(QRectF(2, 12, 60, 40), 9, 9)
    for i, c in enumerate(("#f2b35d", "#f0796b", "#b58cf0", "#6fb7f2", "#7fcf9a", "#f2b35d")):
        p.setBrush(QColor(c if on else "#7d818b"))
        p.drawRoundedRect(QRectF(9 + (i % 3) * 16, 19 + (i // 3) * 14, 13, 11), 3, 3)
    p.end()
    return QIcon(pm)
