"""
The window's sidebar navigation, built from the page list in pages.py: the
main pages on top, and at the foot Settings with its short list of sections.

Clicking Settings opens its list with a short height animation and selects
its first entry; going to a main page folds it away again. The arrow next to
Settings turns as the list opens. Every entry is a small painted row (icon +
text, optional count badge) so selection, hover and RTL mirroring all come
from one place.

Signal `navigated(key)`: a page key from pages.PAGES.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import pages, strings, theme, widgets

_ROW_H = 32
_SUB_ROW_H = 28
_OPEN_MS = 240


class NavRow(QWidget):
    """One clickable sidebar row."""

    clicked = Signal()

    def __init__(self, key: str, text: str, icon_name: Optional[str], sub: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.key = key
        self.icon_name = icon_name
        self.sub = sub
        self._selected = False
        self._hover = False
        self.setFixedHeight(_SUB_ROW_H if sub else _ROW_H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        h = QHBoxLayout(self)
        # sub entries are indented under their parent's text (margins are physical in Qt)
        lead, trail = (38 if sub else 16), 14
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        h.setContentsMargins(trail if rtl else lead, 0, lead if rtl else trail, 0)
        h.setSpacing(8)
        self.icon = QLabel()
        self.icon.setFixedSize(18, 18)
        if icon_name:
            h.addWidget(self.icon)
        self.label = QLabel(text)
        h.addWidget(self.label)
        h.addStretch()
        self.badge = QLabel()
        self.badge.setObjectName("badge")
        self.badge.setFixedHeight(16)
        self.badge.setVisible(False)
        h.addWidget(self.badge)
        self.arrow: Optional["_Arrow"] = None
        self.restyle()

    def set_badge(self, count: int) -> None:
        """A small count at the row's trailing edge; 0 hides it."""
        self.badge.setText(str(count))
        self.badge.setVisible(count > 0)

    def add_arrow(self) -> "_Arrow":
        self.arrow = _Arrow(self)
        self.layout().addWidget(self.arrow)
        return self.arrow

    @property
    def selected(self) -> bool:
        return self._selected

    def set_selected(self, on: bool) -> None:
        if on != self._selected:
            self._selected = on
            self.restyle()

    def restyle(self) -> None:
        t = theme.tokens()
        on = self._selected and not self.sub
        color = t.accent_text if on else t.text
        if self.sub and self._selected:
            # the accent as text: lightened on a dark sidebar so it stays readable
            color = QColor(t.accent).lighter(150).name() if t.dark else t.accent
        weight = 600 if (self._selected and self.sub) else 400
        size = theme.fs(12 if self.sub else 13)
        self.label.setStyleSheet(f"color: {color}; font-size: {size}px; font-weight: {weight}; background: transparent;")
        if self.icon_name:
            px = widgets.icon_pixmap(self.icon_name, 18, QColor(color) if on else None)
            px.setDevicePixelRatio(2.0)
            self.icon.setPixmap(px)
        # On the accent capsule the badge turns into a light pill; else the stylesheet's accent one.
        self.badge.setStyleSheet("background: rgba(255, 255, 255, 70); color: #FFFFFF;" if on else "")
        if self.arrow is not None:
            self.arrow.set_color(QColor(color))
        self.update()

    def enterEvent(self, e) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def paintEvent(self, _e) -> None:  # noqa: N802
        t = theme.tokens()
        fill = None
        if self._selected and not self.sub:
            fill = QColor(t.accent)
        elif self._hover:
            fill = theme.qcolor(t.hover)
        if fill is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(8, 1, -8, -1), 8, 8)
        p.fillPath(path, fill)


class _Arrow(QWidget):
    """A small chevron that turns from pointing sideways (closed) to down (open)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(12, 12)
        self._angle = 0.0  # 0 = closed, 1 = open
        self._color = QColor("#888888")

    def set_open_amount(self, v: float) -> None:
        self._angle = v
        self.update()

    def set_color(self, c: QColor) -> None:
        self._color = c
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(6, 6)
        # closed points to the reading end (left in RTL), open points down
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        start = 180.0 if rtl else 0.0
        end = 90.0
        p.rotate(start + (end - start) * self._angle)
        pen = QPen(self._color, 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        path = QPainterPath()
        path.moveTo(-1.5, -3.5)
        path.lineTo(2.0, 0.0)
        path.lineTo(-1.5, 3.5)
        p.drawPath(path)


class SidebarNav(QWidget):
    navigated = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        self.rows: Dict[str, NavRow] = {}

        for spec in pages.in_group(pages.MAIN):
            row = NavRow(spec.key, spec.title, spec.icon)
            row.clicked.connect(lambda k=spec.key: self.select(k))
            v.addWidget(row)
            self.rows[spec.key] = row
        v.addStretch()

        # Settings sits at the foot, as in most Mac apps, with its sections under it.
        self._sections = [spec.key for spec in pages.in_group(pages.SETTINGS)]
        self.settings = NavRow("settings", strings.NAV_SETTINGS, "gearshape")
        self.rows["settings"] = self.settings
        v.addWidget(self.settings)
        self._arrow = self.settings.add_arrow()

        self.submenu = QWidget()
        sv = QVBoxLayout(self.submenu)
        sv.setContentsMargins(0, 0, 0, 2)
        sv.setSpacing(0)
        self.sub_rows: List[NavRow] = []
        for spec in pages.in_group(pages.SETTINGS):
            row = NavRow(spec.key, spec.title, None, sub=True)
            row.clicked.connect(lambda k=spec.key: self.select(k))
            sv.addWidget(row)
            self.sub_rows.append(row)
            self.rows[spec.key] = row
        self._sub_full = len(self.sub_rows) * _SUB_ROW_H + 2
        self.submenu.setMaximumHeight(0)
        v.addWidget(self.submenu)
        self.settings.clicked.connect(self._on_settings_clicked)

        self._open = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_open_amount)
        self.current = ""

    # ---- sub-menu --------------------------------------------------------
    @property
    def submenu_open(self) -> bool:
        return self._anim.endValue() == 1.0 if self._anim.state() == self._anim.State.Running else self._open >= 0.5

    def _set_open_amount(self, v) -> None:
        self._open = float(v)
        self.submenu.setMaximumHeight(int(round(self._sub_full * self._open)))
        self._arrow.set_open_amount(self._open)

    def set_submenu_open(self, on: bool, animate: bool = True) -> None:
        target = 1.0 if on else 0.0
        self._anim.stop()
        if not animate or not self.isVisible():
            self._set_open_amount(target)
            return
        self._anim.setStartValue(self._open)
        self._anim.setEndValue(target)
        self._anim.setDuration(int(_OPEN_MS * max(0.3, abs(target - self._open))))
        self._anim.start()

    def _on_settings_clicked(self) -> None:
        if self.current in self._sections:
            # already in Settings: the arrow folds or unfolds the list, the page stays
            self.set_submenu_open(not self.submenu_open)
            return
        self.select(self._sections[0])

    # ---- selection ---------------------------------------------------------
    def select(self, key: str, emit: bool = True) -> None:
        key = pages.resolve(key)
        in_settings = key in self._sections
        for k, row in self.rows.items():
            row.set_selected(k == key or (k == "settings" and in_settings))
        self.set_submenu_open(in_settings)
        changed = key != self.current
        self.current = key
        if emit and changed:
            self.navigated.emit(key)

    def set_badge(self, key: str, count: int) -> None:
        row = self.rows.get(key)
        if row is not None:
            row.set_badge(count)

    def restyle(self) -> None:
        for row in self.rows.values():
            row.restyle()
