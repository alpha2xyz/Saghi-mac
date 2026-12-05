"""
Small reusable pieces of the macOS-style design (see theme.py):

  ToggleSwitch   a macOS switch. Subclasses QCheckBox, so isChecked(),
                 setChecked() and the toggled signal behave exactly like
                 the checkboxes it replaces.
  SettingsCard   a rounded group of rows (title + optional hint on one
                 side, the control on the other, a hairline between rows),
                 like System Settings.
  ColorDot       a round colour swatch button (waveform colour presets).
  StatusDot      the little coloured engine-status dot.
  DragArea       an empty strip that moves the window when dragged (the
                 title bar is merged into the content on macOS, see
                 macos_glass.py).
  icon(name)     SF Symbol icons (see sf_symbols.py), tinted per theme.
  IconButton     a flat toolbar button: an SF Symbol (and optional text) that
                 only shows a rounded highlight on hover.
  PageBar        a page's strip in the window toolbar: title, then its actions.
  Segmented      a macOS segmented control (two or three choices).
  EmptyState     symbol + one sentence + optional button for an empty page.
  TwoLineDelegate  list rows with a main line and a small secondary line.

Anything that paints with theme colours has a restyle() method; the main
window calls it on every descendant when light/dark changes.

RTL: every row is a QHBoxLayout, which Qt mirrors automatically under the
app-wide RightToLeft direction (ui/app.py) -- titles land on the right and
controls on the left without any manual juggling. ToggleSwitch mirrors its
knob the same way (on = knob toward the leading edge's opposite side, as
macOS does in Arabic).
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import (
    QVariantAnimation,
    Property,
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QStackedWidget,
    QGraphicsOpacityEffect,
    QAbstractButton,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import sf_symbols, strings, theme


# ---- switch -----------------------------------------------------------------


class ToggleSwitch(QCheckBox):
    _W = 38
    _H = 22

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self._W, self._H)
        self._pos = 0.0
        self._anim = QPropertyAnimation(self, b"knobPosition", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def sizeHint(self) -> QSize:  # noqa: N802 -- Qt override
        return QSize(self._W, self._H)

    def hitButton(self, pos) -> bool:  # noqa: N802 -- Qt override
        return self.rect().contains(pos)

    def setChecked(self, checked: bool) -> None:  # noqa: N802 -- Qt API name
        super().setChecked(checked)
        # Programmatic set (initial state): jump, don't animate.
        self._anim.stop()
        self._pos = 1.0 if checked else 0.0
        self.update()

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def _get_pos(self) -> float:
        return self._pos

    def _set_pos(self, value: float) -> None:
        self._pos = value
        self.update()

    knobPosition = Property(float, _get_pos, _set_pos)

    def paintEvent(self, event) -> None:  # noqa: N802 -- Qt override
        t = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track = QRectF(0.5, 0.5, self._W - 1, self._H - 1)
        off = QColor("#3A3A3C") if t.dark else QColor("#E3E3E8")
        on = QColor(t.accent)
        mix = self._pos
        color = QColor(
            int(off.red() + (on.red() - off.red()) * mix),
            int(off.green() + (on.green() - off.green()) * mix),
            int(off.blue() + (on.blue() - off.blue()) * mix),
        )
        if not self.isEnabled():
            color.setAlpha(110)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(track, track.height() / 2, track.height() / 2)

        margin = 2.0
        d = self._H - 2 * margin
        travel = self._W - 2 * margin - d
        frac = (1.0 - self._pos) if self.isRightToLeft() else self._pos
        x = margin + travel * frac
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(QRectF(x, margin + 0.8, d, d))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, margin, d, d))
        p.end()


# ---- cards ---------------------------------------------------------------------


def label(text: str = "", object_name: str = "", wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if object_name:
        lbl.setObjectName(object_name)
    if wrap:
        lbl.setWordWrap(True)
    if lbl.layoutDirection() == Qt.LayoutDirection.RightToLeft:
        # Qt aligns a label by its text, so a Latin-only one (a model name, a
        # size) would sit on the far side of an Arabic window.
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter)
    return lbl


def separator() -> QFrame:
    line = QFrame()
    line.setObjectName("separator")
    line.setFixedHeight(1)
    return line


class SettingsCard(QFrame):
    """A rounded card of rows. Use add_row() for 'title/hint ... control' rows, add_widget() for anything else."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 4, 16, 4)
        self._layout.setSpacing(0)
        self._rows = 0

    def _add_separator_if_needed(self) -> None:
        if self._rows:
            self._layout.addWidget(separator())
        self._rows += 1

    def add_row(self, title: str, control: Optional[QWidget] = None, hint: str = "") -> QWidget:
        self._add_separator_if_needed()
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 10, 0, 10)
        h.setSpacing(16)

        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(title, "rowTitle"))
        if hint:
            texts.addWidget(label(hint, "rowHint", wrap=True))
        h.addLayout(texts, 1)
        if control is not None:
            h.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        self._layout.addWidget(row)
        return row

    def add_widget(self, widget: QWidget, margins: tuple = (0, 10, 0, 10)) -> QWidget:
        self._add_separator_if_needed()
        wrapper = QWidget()
        v = QVBoxLayout(wrapper)
        v.setContentsMargins(*margins)
        v.addWidget(widget)
        self._layout.addWidget(wrapper)
        return wrapper


def section(title: str, card: QWidget) -> QWidget:
    """A section title above a card, like System Settings' grouped lists."""
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(6)
    v.addWidget(label(title, "sectionTitle"))
    v.addWidget(card)
    return box


def hbox(*widgets, stretch_end: bool = True, spacing: int = 8) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(spacing)
    for item in widgets:
        h.addWidget(item)
    if stretch_end:
        h.addStretch()
    return w


# ---- small visual pieces ----------------------------------------------------------


class ColorDot(QAbstractButton):
    """A round, checkable colour swatch."""

    def __init__(self, color: str, parent=None) -> None:
        super().__init__(parent)
        self.color = color
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(24, 24)
        self.setToolTip(color)

    def set_color(self, color: str) -> None:
        self.color = color
        self.setToolTip(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 -- Qt override
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.setBrush(QColor(self.color))
        p.drawEllipse(r)
        if self.isChecked():
            ring = QPen(QColor(self.color), 2)
            p.setPen(ring)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(r.center(), 3, 3)
        p.end()


class StatusDot(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self._color = QColor(theme.STATUS_COLORS["cold"])

    def set_state(self, state: str) -> None:
        self._color = QColor(theme.STATUS_COLORS.get(state, theme.STATUS_COLORS["cold"]))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 -- Qt override
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(QRectF(1, 1, 8, 8))
        p.end()


class DragArea(QWidget):
    """Moves the window when dragged -- stands in for the title bar merged away on macOS."""

    double_clicked = Signal()

    def __init__(self, height: int, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def mousePressEvent(self, event) -> None:  # noqa: N802 -- Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None:
                handle.startSystemMove()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 -- Qt override
        # macOS convention: double-clicking the title bar zooms the window.
        win = self.window()
        win.showNormal() if win.isMaximized() else win.showMaximized()
        super().mouseDoubleClickEvent(event)


# ---- icons ---------------------------------------------------------------------------
# The drawing (native SF Symbols on macOS, QPainter look-alikes elsewhere) lives in
# sf_symbols.py. This section keeps the short names the pages were written with
# working; any SF Symbol name passes straight through.

_LEGACY_ICON_NAMES = {
    "home": "house",
    "history": "clock",
    "filejob": "waveform",
    "settings": "gearshape",
    "drop": "square.and.arrow.down",
    "empty": "doc.text",
}


def icon_pixmap(name: str, size: int, color: Optional[QColor] = None, device_pixel_ratio: float = 2.0) -> QPixmap:
    symbol = _LEGACY_ICON_NAMES.get(name, name)
    try:
        return sf_symbols.pixmap(symbol, size, color, dpr=device_pixel_ratio)
    except KeyError:
        # Symbol with no bundled fallback drawing and no native SF Symbols
        # (non-macOS test runs): use a generic glyph rather than crash.
        return sf_symbols.pixmap("doc.text", size, color, dpr=device_pixel_ratio)


def icon(name: str, size: int = 18) -> QIcon:
    """Normal-state icon in the text colour, selected-state icon in white (sits on the accent capsule)."""
    ic = QIcon()
    ic.addPixmap(icon_pixmap(name, size), QIcon.Mode.Normal)
    ic.addPixmap(icon_pixmap(name, size, QColor(theme.tokens().accent_text)), QIcon.Mode.Selected)
    return ic


def confirm_destructive(parent, title: str, text: str) -> bool:
    """A macOS-style 'are you sure?' sheet with a red Delete button. Returns True to go ahead."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(title)
    box.setText(title)
    box.setInformativeText(text)
    delete_btn = box.addButton(strings.DELETE, QMessageBox.ButtonRole.DestructiveRole)
    cancel_btn = box.addButton(strings.CANCEL, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel_btn)
    box.exec()
    return box.clickedButton() is delete_btn


class FadeStack(QStackedWidget):
    """A QStackedWidget whose new page fades and rises in (~0.22 s) instead of popping."""

    FADE_MS = 220
    RISE_PX = 8

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802 -- Qt override
        if index == self.currentIndex() or not self.isVisible():
            super().setCurrentIndex(index)
            return
        super().setCurrentIndex(index)
        page = self.currentWidget()
        if page is None:
            return
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0.0)
        page.setGraphicsEffect(effect)
        anim = QVariantAnimation(page)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(self.FADE_MS)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        base = page.pos()

        def frame(v) -> None:
            effect.setOpacity(float(v))
            page.move(base.x(), base.y() + int(round(self.RISE_PX * (1 - float(v)))))

        def done() -> None:
            page.move(base)
            page.setGraphicsEffect(None)  # no effect left: full-speed painting

        anim.valueChanged.connect(frame)
        anim.finished.connect(done)
        anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)


# ---- toolbar pieces --------------------------------------------------------------


class IconButton(QToolButton):
    """A flat toolbar-style button: an SF Symbol, optional text beside it, a tooltip that names it."""

    def __init__(self, symbol: str, tooltip: str, text: str = "", size: int = 16, danger: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("toolbarButton")
        self._symbol = symbol
        self._size = size
        self._danger = danger
        self.setAutoRaise(True)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setIconSize(QSize(size, size))
        if text:
            self.setText(text)
            self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        else:
            self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            self.setFixedSize(size + 14, size + 12)
        self.restyle()

    def set_symbol(self, symbol: str) -> None:
        self._symbol = symbol
        self.restyle()

    def restyle(self) -> None:
        t = theme.tokens()
        color = QColor(t.danger) if self._danger else QColor(t.text)
        faded = QColor(t.text_secondary)
        faded.setAlpha(120)
        ic = QIcon()
        ic.addPixmap(icon_pixmap(self._symbol, self._size, color), QIcon.Mode.Normal)
        ic.addPixmap(icon_pixmap(self._symbol, self._size, faded), QIcon.Mode.Disabled)
        self.setIcon(ic)


class ElidedLabel(QLabel):
    """A one-line label that shortens with "…" instead of forcing its parent wider."""

    def __init__(self, text: str = "", object_name: str = "", parent=None) -> None:
        super().__init__(parent)
        self._full = text
        if object_name:
            self.setObjectName(object_name)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(24)
        super().setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 -- Qt API name
        self._full = text
        self._elide()

    def text(self) -> str:
        return self._full

    def _elide(self) -> None:
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(0, self.width() - 2))
        super().setText(shown)

    def resizeEvent(self, event) -> None:  # noqa: N802 -- Qt override
        super().resizeEvent(event)
        self._elide()

    def sizeHint(self) -> QSize:  # noqa: N802 -- Qt override
        return QSize(self.fontMetrics().horizontalAdvance(self._full) + 4, super().sizeHint().height())


class PageBar(QWidget):
    """A page's part of the window toolbar: [leading items] title ......... [actions].

    The window puts it right after the sidebar toggle. A page that needs
    toolbar items keeps one as `self.bar`; other pages get a title-only bar.
    """

    def __init__(self, title: str = "", parent=None) -> None:
        super().__init__(parent)
        self._h = QHBoxLayout(self)
        self._h.setContentsMargins(0, 0, 0, 0)
        self._h.setSpacing(4)
        self.title = ElidedLabel(title, "toolbarTitle")
        self._h.addWidget(self.title, 1)
        self._lead = 0

    def set_title(self, text: str) -> None:
        self.title.setText(text)

    def add_leading(self, widget: QWidget) -> QWidget:
        """Before the title (a back button)."""
        self._h.insertWidget(self._lead, widget)
        self._lead += 1
        return widget

    def add(self, widget: QWidget) -> QWidget:
        """An action at the trailing edge, in the order added."""
        self._h.addWidget(widget)
        return widget


class Segmented(QWidget):
    """A macOS segmented control. Same small API as QTabBar: addTab, currentIndex, setCurrentIndex, currentChanged."""

    currentChanged = Signal(int)  # noqa: N815 -- mirrors QTabBar

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("segmented")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._h = QHBoxLayout(self)
        self._h.setContentsMargins(2, 2, 2, 2)
        self._h.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idToggled.connect(lambda i, on: on and self.currentChanged.emit(i))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def addTab(self, text: str) -> int:  # noqa: N802 -- mirrors QTabBar
        b = QPushButton(text)
        b.setObjectName("segment")
        b.setCheckable(True)
        b.setMinimumWidth(84)
        index = len(self._group.buttons())
        self._group.addButton(b, index)
        self._h.addWidget(b)
        if index == 0:
            b.setChecked(True)
        return index

    def count(self) -> int:
        return len(self._group.buttons())

    def currentIndex(self) -> int:  # noqa: N802 -- mirrors QTabBar
        return self._group.checkedId()

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802 -- mirrors QTabBar
        b = self._group.button(index)
        if b is not None:
            b.setChecked(True)


class EmptyState(QWidget):
    """What an empty page shows: a symbol, a title, one sentence, and at most one button."""

    def __init__(self, symbol: str, title: str, hint: str = "", button: Optional[QPushButton] = None, parent=None) -> None:
        super().__init__(parent)
        self._symbol = symbol
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 0, 24, 0)
        v.setSpacing(6)
        v.addStretch(2)
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.icon)
        v.addSpacing(6)
        self.title = label(title, "emptyTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.title)
        self.hint = label(hint, "secondaryText", wrap=True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setVisible(bool(hint))
        v.addWidget(self.hint)
        self.button = button
        if button is not None:
            v.addSpacing(10)
            v.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addStretch(3)
        self.restyle()

    def set_text(self, title: str, hint: str = "") -> None:
        self.title.setText(title)
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))

    def restyle(self) -> None:
        self.icon.setPixmap(icon_pixmap(self._symbol, 44, QColor(theme.tokens().text_secondary)))


# ---- list rows ------------------------------------------------------------------------

ROLE_MAIN = Qt.ItemDataRole.UserRole + 20  # the row's main line
ROLE_META = Qt.ItemDataRole.UserRole + 21  # the small secondary line
ROLE_HEADING = Qt.ItemDataRole.UserRole + 22  # True: a group heading, not a row


class TwoLineDelegate(QStyledItemDelegate):
    """Rounded two-line rows: a main line and a small secondary one.

    meta_first: the small line sits above the main one (History: date, then text)
    instead of below it (Meetings: title, then time and length).
    accent_selection: the selected row gets the accent capsule; False for lists
    where a click opens the row instead of selecting it.
    """

    _PAD_Y = 8
    _GAP = 2

    def __init__(self, parent=None, meta_first: bool = False, accent_selection: bool = True) -> None:
        super().__init__(parent)
        self._meta_first = meta_first
        self._accent = accent_selection

    @staticmethod
    def _fonts():
        body = QApplication.font()
        small = QFont(body)
        if small.pixelSize() > 0:
            small.setPixelSize(max(9, small.pixelSize() - 2))
        else:
            small.setPointSizeF(max(8.0, small.pointSizeF() - 2))
        return small, body

    def sizeHint(self, option, index) -> QSize:  # noqa: N802 -- Qt override
        small, body = self._fonts()
        if index.data(ROLE_HEADING):
            return QSize(option.rect.width(), QFontMetrics(small).height() + 16)
        h = QFontMetrics(small).height() + self._GAP + QFontMetrics(body).height() + 2 * self._PAD_Y + 4
        return QSize(option.rect.width(), h)

    def paint(self, painter: QPainter, option, index) -> None:
        t = theme.tokens()
        small, body = self._fonts()
        rtl = option.direction == Qt.LayoutDirection.RightToLeft
        align = Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(option.rect).adjusted(4, 2, -4, -2)
        if index.data(ROLE_HEADING):
            small.setWeight(QFont.Weight.DemiBold)
            painter.setFont(small)
            painter.setPen(QPen(QColor(t.text_secondary)))
            painter.drawText(rect.adjusted(12, 6, -12, 0), int(align | Qt.AlignmentFlag.AlignVCenter), index.data(ROLE_MAIN) or "")
            painter.restore()
            return
        selected = self._accent and bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(t.accent) if selected else theme.qcolor(t.hover))
            painter.drawRoundedRect(rect, 9, 9)

        primary = QColor(t.accent_text) if selected else QColor(t.text)
        secondary = QColor(255, 255, 255, 200) if selected else QColor(t.text_secondary)
        text_rect = rect.adjusted(12, self._PAD_Y, -12, -self._PAD_Y)
        fm_small, fm = QFontMetrics(small), QFontMetrics(body)
        meta_y = text_rect.top() if self._meta_first else text_rect.top() + fm.height() + self._GAP
        main_y = text_rect.top() + fm_small.height() + self._GAP if self._meta_first else text_rect.top()

        painter.setFont(small)
        painter.setPen(QPen(secondary))
        painter.drawText(
            QRectF(text_rect.left(), meta_y, text_rect.width(), fm_small.height()),
            int(align | Qt.AlignmentFlag.AlignVCenter),
            fm_small.elidedText(index.data(ROLE_META) or "", Qt.TextElideMode.ElideRight, int(text_rect.width())),
        )
        painter.setFont(body)
        painter.setPen(QPen(primary))
        painter.drawText(
            QRectF(text_rect.left(), main_y, text_rect.width(), fm.height()),
            int(align | Qt.AlignmentFlag.AlignVCenter),
            fm.elidedText(index.data(ROLE_MAIN) or "", Qt.TextElideMode.ElideRight, int(text_rect.width())),
        )
        painter.restore()
