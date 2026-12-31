"""
Home page: three usage stats and how to dictate.

Stats come from history.stats() (words and recording time) and are shown as
compact Arabic durations. With set_recent_enabled(True) a card lists the last
three dictations, each with a copy button. Typing-time saved assumes 40 words per minute.
The model is chosen on the Models page (Settings), not here.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QEasingCurve, QTimer, Qt, QVariantAnimation
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import history
from . import strings, widgets
from .history_page import _format_created_at

logger = logging.getLogger("saghi.ui.home_page")

TYPING_WORDS_PER_MINUTE = 40
_REFRESH_MS = 5000  # live refresh while visible (history has no change signal)
_RECENT_COUNT = 3
_COPIED_MS = 1500  # how long the tick stays on a copy button
_RECENT_LINE_PX = 22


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


def _key_cap(text: str) -> QLabel:
    cap = widgets.label(strings.isolate_ltr(text), "keyCap")
    cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
    cap.setMinimumWidth(52)
    return cap


def _first_line(text: str) -> str:
    line = next((s.strip() for s in (text or "").splitlines() if s.strip()), "")
    # A line that opens with an English word must still read right to left.
    if any("\u0600" <= c <= "\u06ff" for c in line):
        line = "\u200f" + line
    return line


class _RecentRow(QWidget):
    """One dictation: its first line, when it was said, and a copy button."""

    def __init__(self, entry: dict) -> None:
        super().__init__()
        self._text = entry.get("text") or entry.get("raw_text") or ""
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.line = widgets.ElidedLabel(_first_line(self._text), "rowTitle")
        self.line.setTextFormat(Qt.TextFormat.PlainText)  # dictated text is never markup
        if self.line.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            self.line.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter
            )
        self.line.setFixedHeight(_RECENT_LINE_PX)  # digits or English must not make one row taller
        texts.addWidget(self.line)
        texts.addWidget(widgets.label(_format_created_at(entry.get("created_at", "")), "rowHint"))
        h.addLayout(texts, 1)
        self.copy_btn = widgets.IconButton("doc.on.doc", strings.HOME_RECENT_COPY)
        self.copy_btn.clicked.connect(self._copy)
        h.addWidget(self.copy_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.copied = False
        self._tick = QTimer(self)  # dies with the row
        self._tick.setSingleShot(True)
        self._tick.setInterval(_COPIED_MS)
        self._tick.timeout.connect(self._reset)

    def _show(self, copied: bool) -> None:
        self.copied = copied
        self.copy_btn.set_symbol("checkmark" if copied else "doc.on.doc")
        self.copy_btn.setToolTip(strings.HOME_RECENT_COPIED if copied else strings.HOME_RECENT_COPY)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self._text)
        self._show(True)
        self._tick.start()

    def _reset(self) -> None:
        self._show(False)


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

        # ---- last dictations (off unless switched on) ------------------------
        self._recent_enabled = False
        self._recent_ids: list[int] = []
        self.recent_rows: list[_RecentRow] = []
        self._recent_card = None
        self.recent_box = QWidget()
        self._recent_layout = QVBoxLayout(self.recent_box)
        self._recent_layout.setContentsMargins(0, 0, 0, 0)
        self._recent_layout.setSpacing(6)
        self._recent_layout.addWidget(widgets.label(strings.HOME_RECENT_TITLE, "sectionTitle"))
        self.recent_box.hide()
        column.addWidget(self.recent_box)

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
        self._refresh_recent()
        try:
            stats = compute_stats(history.stats())
        except Exception:  # noqa: BLE001 -- decoration; keep the page alive
            logger.exception("Could not read history stats")
            return
        self.saved_stat.set_value(stats["saved_s"], from_zero=count_up)
        self.words_stat.set_value(stats["words"], from_zero=count_up)
        self.spoken_stat.set_value(stats["spoken_s"], from_zero=count_up)

    # ---- last dictations --------------------------------------------------------

    def set_recent_enabled(self, enabled: bool) -> None:
        self._recent_enabled = bool(enabled)
        self._refresh_recent()

    def _refresh_recent(self) -> None:
        if not self._recent_enabled:
            self.recent_box.hide()
            return
        try:
            entries = history.recent(_RECENT_COUNT)
            ids = [e["id"] for e in entries]
            # Rebuilt only when the rows change, so a "copied" tick survives the timer.
            if ids != self._recent_ids:
                self._build_recent(entries)
                self._recent_ids = ids
            self.recent_box.setVisible(bool(entries))
        except Exception:  # noqa: BLE001 -- extra card; keep the page alive
            logger.exception("Could not read the last dictations")

    def _build_recent(self, entries: list[dict]) -> None:
        if self._recent_card is not None:
            self._recent_layout.removeWidget(self._recent_card)
            self._recent_card.hide()
            self._recent_card.deleteLater()
        self._recent_card = widgets.SettingsCard()
        self.recent_rows = [_RecentRow(e) for e in entries]
        for row in self.recent_rows:
            self._recent_card.add_widget(row, margins=(0, 9, 0, 9))
        self._recent_layout.addWidget(self._recent_card)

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
        self.hotkey_cap.setText(strings.isolate_ltr(strings.hotkey_symbols(s.hotkey)))
        tap = bool(getattr(s, "tap_to_toggle", True))
        self.hotkey_text.setText(strings.HOME_HOWTO_HOLD_AND_TAP if tap else strings.HOME_HOWTO_HOLD_ONLY)

    def _on_settings_changed(self, s) -> None:
        try:
            self._apply_hotkey(s)
        except RuntimeError:
            pass  # the page was deleted while the listener stayed registered
