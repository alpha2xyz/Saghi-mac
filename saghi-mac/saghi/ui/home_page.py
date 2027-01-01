"""
Home page: three usage stats and how to dictate.

Stats come from history.stats() (words and recording time) and are shown as
compact Arabic durations. Typing-time saved assumes 40 words per minute.
The model is chosen on the Models page (Settings), not here.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QEasingCurve, QSize, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import history
from ..hotkey_spec import MIC_COMBO, active_hotkey
from . import sf_symbols, strings, widgets

logger = logging.getLogger("saghi.ui.home_page")

TYPING_WORDS_PER_MINUTE = 40
_REFRESH_MS = 5000  # live refresh while visible (history has no change signal)


def compute_stats(entries_stats: dict) -> dict:
    """{"words", "spoken_s", "saved_s"}: saved = typing time at 40 wpm minus speaking time, floored at 0."""
    words = int(entries_stats.get("words", 0))
    spoken = float(entries_stats.get("spoken_s", 0.0))
    typing_s = words / TYPING_WORDS_PER_MINUTE * 60
    return {"words": words, "spoken_s": spoken, "saved_s": max(0.0, typing_s - spoken)}


class _Stat(QFrame):
    """A stat card whose number counts up to its value (ease-out, ~1.8 s)."""

    COUNT_MS = 1800  # slow enough to watch the numbers climb

    def __init__(self, caption: str, fmt=lambda v: str(int(round(v)))) -> None:
        super().__init__()
        self.setObjectName("card")
        self._fmt = fmt
        self._shown = 0.0
        self._target = 0.0
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(4)
        self.value = widgets.label(fmt(0), "statValue")
        self.value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cap = widgets.label(caption, "rowHint")
        cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.value)
        v.addWidget(cap)
        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        self._anim.valueChanged.connect(self._on_frame)

    def _on_frame(self, v) -> None:
        self._shown = float(v)
        self.value.setText(self._fmt(self._shown))

    def set_value(self, target: float, from_zero: bool = False) -> None:
        """Count from 0 (page just opened) or from what is shown now (a live refresh)."""
        target = float(target)
        start = 0.0 if from_zero else self._shown
        self._target = target
        self._anim.stop()
        if start == target:
            self._on_frame(target)
            return
        self._anim.setStartValue(start)
        self._anim.setEndValue(target)
        self._anim.setDuration(self.COUNT_MS if from_zero else 500)
        self._anim.start()

    @property
    def target(self) -> float:
        return self._target


class _KeyCap(QLabel):
    """A key's label; `mic` adds Apple's microphone symbol, as printed on the F5 key."""

    _GLYPH = 16
    _GAP = 5
    _INSET = 11  # the border and side padding of #keyCap in theme.py

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setObjectName("keyCap")
        self.setMinimumWidth(52)
        self.set_mic(False)

    def set_mic(self, on: bool) -> None:
        self.mic = on
        side = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute if on else Qt.AlignmentFlag.AlignHCenter
        self.setAlignment(side | Qt.AlignmentFlag.AlignVCenter)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 -- Qt override
        extra = self._GLYPH + self._GAP if self.mic else 0
        return super().sizeHint() + QSize(extra, 0)

    minimumSizeHint = sizeHint  # noqa: N815 -- Qt override

    def paintEvent(self, event) -> None:  # noqa: N802 -- Qt override
        super().paintEvent(event)
        if not self.mic:
            return
        color = self.palette().color(self.foregroundRole())  # follows light / dark
        glyph = sf_symbols.pixmap("mic", self._GLYPH, color, dpr=self.devicePixelRatioF())
        painter = QPainter(self)
        painter.drawPixmap(self._INSET, (self.height() - self._GLYPH) // 2, glyph)
        painter.end()


def _key_cap(text: str) -> _KeyCap:
    return _KeyCap(strings.isolate_ltr(text))


class HomePage(QWidget):
    def __init__(self, settings_manager, parent=None) -> None:
        super().__init__(parent)
        self._sm = settings_manager

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        self._scroll = scroll
        body = QWidget()
        body.setObjectName("scrollBody")
        scroll.setWidget(body)
        column = QVBoxLayout(body)
        column.setContentsMargins(24, 8, 24, 16)
        column.setSpacing(16)

        # ---- stats ----------------------------------------------------------
        row = QHBoxLayout()
        row.setSpacing(12)
        self.saved_stat = _Stat(strings.HOME_STAT_SAVED, strings.format_duration)
        self.words_stat = _Stat(strings.HOME_STAT_WORDS)
        self.spoken_stat = _Stat(strings.HOME_STAT_SPOKEN, strings.format_duration)
        for stat in (self.saved_stat, self.words_stat, self.spoken_stat):
            row.addWidget(stat, 1)
        column.addLayout(row)

        # ---- how to use -----------------------------------------------------
        self.howto_card = widgets.SettingsCard()
        self.hotkey_cap = _key_cap("")
        self.hotkey_text = widgets.label("", "rowTitle", wrap=True)
        self.howto_card.add_widget(self._how_row(self.hotkey_cap, self.hotkey_text))
        self.howto_card.add_widget(
            self._how_row(_key_cap("esc"), widgets.label(strings.HOME_HOWTO_ESC, "rowTitle", wrap=True))
        )
        column.addWidget(widgets.section(strings.HOME_HOWTO_TITLE, self.howto_card))

        column.addStretch()
        settings_manager.on_change(self._on_settings_changed)

        self._timer = QTimer(self)
        self._timer.setInterval(_REFRESH_MS)
        self._timer.timeout.connect(self.refresh)
        self._apply_hotkey(settings_manager.current)
        self.refresh()

    @staticmethod
    def _how_row(cap: QWidget, text: QWidget) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        h.addWidget(cap, 0, Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(text, 1)
        return w

    # ---- stats ----------------------------------------------------------------

    def refresh(self, count_up: bool = False) -> None:
        try:
            stats = compute_stats(history.stats())
        except Exception:  # noqa: BLE001 -- decoration; keep the page alive
            logger.exception("Could not read history stats")
            return
        self.saved_stat.set_value(stats["saved_s"], from_zero=count_up)
        self.words_stat.set_value(stats["words"], from_zero=count_up)
        self.spoken_stat.set_value(stats["spoken_s"], from_zero=count_up)

    def showEvent(self, event) -> None:  # noqa: N802 -- Qt override
        super().showEvent(event)
        self._scroll.verticalScrollBar().setValue(0)  # always open at the top (the stats)
        self.refresh(count_up=True)
        self._timer.start()

    def finish_animations(self) -> None:
        """Jump every counter to its final value (tests, screenshots)."""
        for stat in (self.saved_stat, self.words_stat, self.spoken_stat):
            stat._anim.stop()
            stat._on_frame(stat.target)

    def hideEvent(self, event) -> None:  # noqa: N802 -- Qt override
        super().hideEvent(event)
        self._timer.stop()

    # ---- hotkey line -------------------------------------------------------------

    def _apply_hotkey(self, s) -> None:
        hotkey = active_hotkey(s)
        self.hotkey_cap.setText(strings.isolate_ltr(strings.hotkey_symbols(hotkey)))
        self.hotkey_cap.set_mic(hotkey == MIC_COMBO)
        tap = bool(getattr(s, "tap_to_toggle", True))
        self.hotkey_text.setText(strings.HOME_HOWTO_HOLD_AND_TAP if tap else strings.HOME_HOWTO_HOLD_ONLY)

    def _on_settings_changed(self, s) -> None:
        try:
            self._apply_hotkey(s)
        except RuntimeError:
            pass  # the page was deleted while the listener stayed registered
