"""
History page: search saved transcripts (saghi.history.search(), SQLite --
see history.py) and show the full text of a selected entry.

Layout: a list of two-line entries (date + source, then the start of the
text) and the selected entry in a card with its details (duration, language,
cleanup level) and actions: copy, raw text, export as a .txt file, delete.
With set_retry_enabled(True) a second action row offers to transcribe the
entry's saved recording again (Arabic or English); the result is a new entry
and the original stays.
The two sit side by side in a wide window and stack in a narrow one. An
empty history shows a friendly empty state instead of two blank panes.

Entries are written by api.py, filejobs.py and ui/dictation.py; apart from
those retries, this page only reads them, deletes single entries, and exports
them.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import history
from . import strings, widgets

logger = logging.getLogger("saghi.ui.history_page")

_RETRY_MAX_S = 5 * 60
_RETRY_LANGUAGES = ("ar", "en")
# The menu mark is part of the text: the native indicator overlaps a styled button's label.
_RETRY_BTN_STYLE = "QPushButton::menu-indicator { image: none; width: 0px; }"
_MENU_MARK = "  ▾"
# Below this page height the stacked layout tightens up to make room for the retry row.
_COMPACT_HEIGHT = 520

_SEARCH_LIMIT = 50
# From this page width the list and the text sit side by side.
_SIDE_BY_SIDE_WIDTH = 620

_ROLE_ID = Qt.ItemDataRole.UserRole


def _format_created_at(iso_str: str) -> str:
    """
    history.created_at is stored as a full UTC ISO-8601 timestamp with
    microseconds (see history.py's schema docstring) -- far too noisy for
    a list row. Show local "YYYY-MM-DD HH:MM" and isolate it per
    strings.py's mixed-text rule (it's a Latin/numeric run sitting next to
    Arabic text). Falls back to the raw string if it somehow doesn't parse,
    rather than raising out of a list-rendering loop.
    """
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is not None:
            dt = dt.astimezone()  # show the user's local time, not UTC
        return strings.isolate_ltr(dt.strftime("%Y-%m-%d %H:%M"))
    except (ValueError, TypeError):
        return strings.isolate_ltr(iso_str)


class _RetryWorker(QThread):
    """Reads one saved recording and transcribes it off the UI thread (the engine's lock
    makes it wait for a live dictation, and the other way round). Local model only."""

    finished_ok = Signal(object)  # engine.TranscribeResult
    failed = Signal()

    def __init__(self, engine, path: Path, language: str, cleanup_level: str, parent=None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._path = path
        self._language = language
        self._cleanup_level = cleanup_level

    def run(self) -> None:  # noqa: N802 -- QThread override
        try:
            import soundfile as sf

            audio, sr = sf.read(str(self._path), dtype="float32")
            result = self._engine.transcribe_array(
                audio, sr, language=self._language, cleanup_level=self._cleanup_level
            )
            self.finished_ok.emit(result)
        except Exception:  # noqa: BLE001 -- shown on the page instead of crashing the app
            logger.exception("Transcribing %s again failed", self._path.name)
            self.failed.emit()


class HistoryPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self._entries: dict[int, dict] = {}
        self._selected_id: Optional[int] = None
        self._showing_raw = False

        self._engine = None
        self._settings_manager = None
        self._retry_enabled = False
        self._busy_check: Optional[Callable[[], bool]] = None
        self._worker: Optional[_RetryWorker] = None
        self._job: Optional[tuple] = None  # (entry id, wav path, cleanup level) being retried
        self._message: Optional[tuple] = None  # (entry id, text, is error)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 8, 24, 16)
        layout.setSpacing(10)

        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(strings.HISTORY_SEARCH_PLACEHOLDER)
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setMaximumWidth(360)
        self.search_box.textChanged.connect(self._on_search_changed)
        layout.addWidget(self.search_box)

        # ---- list + detail --------------------------------------------------
        self._stack = QStackedWidget()
        layout.addWidget(self._stack, 1)

        splitter = QSplitter(Qt.Orientation.Vertical)  # resizeEvent turns it sideways when there is room
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)
        self._splitter = splitter

        list_card = widgets.SettingsCard()
        list_card.layout().setContentsMargins(6, 6, 6, 6)
        self.results_list = QListWidget()
        self.results_list.setObjectName("historyList")
        self.results_list.setItemDelegate(widgets.TwoLineDelegate(self.results_list, meta_first=True))
        self.results_list.setMouseTracking(True)
        self.results_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Long entries would otherwise force a horizontal scrollbar -- the
        # delegate elides instead, which reads far better in a list column.
        self.results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.results_list.currentRowChanged.connect(self._on_row_changed)
        list_card.layout().addWidget(self.results_list)
        list_card.setMinimumHeight(130)
        self._list_card = list_card
        splitter.addWidget(list_card)

        detail_card = widgets.SettingsCard()
        dl = detail_card.layout()
        dl.setContentsMargins(18, 14, 18, 14)
        dl.setSpacing(10)
        self._detail_layout = dl
        self.meta_label = widgets.label("", "secondaryText", wrap=True)
        dl.addWidget(self.meta_label)
        dl.addWidget(widgets.separator())
        self.detail_view = QPlainTextEdit()
        self.detail_view.setObjectName("cardText")
        self.detail_view.setReadOnly(True)
        self.detail_view.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        dl.addWidget(self.detail_view, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.copy_btn = QPushButton(strings.HISTORY_COPY_BUTTON)
        self.copy_btn.clicked.connect(self._copy_text)
        btn_row.addWidget(self.copy_btn)

        self.raw_toggle_btn = QPushButton(strings.HISTORY_RAW_TOGGLE)
        self.raw_toggle_btn.setCheckable(True)
        self.raw_toggle_btn.toggled.connect(self._on_raw_toggled)
        btn_row.addWidget(self.raw_toggle_btn)

        self.export_btn = QPushButton(strings.HISTORY_EXPORT_BUTTON)
        self.export_btn.clicked.connect(lambda: self.export_selected())
        btn_row.addWidget(self.export_btn)
        btn_row.addStretch()

        self.delete_btn = widgets.IconButton("trash", strings.HISTORY_DELETE_BUTTON)
        self.delete_btn.clicked.connect(lambda: self.delete_selected())
        btn_row.addWidget(self.delete_btn)
        dl.addLayout(btn_row)

        # Its own row: a fourth button does not fit the row above in a narrow window.
        self.retry_row = QWidget()
        rl = QHBoxLayout(self.retry_row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        self.retry_btn = QPushButton(strings.HISTORY_RETRY_BUTTON + _MENU_MARK)
        self.retry_btn.setStyleSheet(_RETRY_BTN_STYLE)
        self.retry_menu = QMenu(self.retry_btn)
        for code in _RETRY_LANGUAGES:
            action = self.retry_menu.addAction(strings.LANGUAGE_LABELS[code])
            action.triggered.connect(lambda _checked=False, c=code: self.retry_selected(c))
        self.retry_btn.setMenu(self.retry_menu)
        rl.addWidget(self.retry_btn)
        self.retry_status = widgets.label("", "secondaryText", wrap=True)
        rl.addWidget(self.retry_status, 1)
        self.retry_row.hide()
        dl.addWidget(self.retry_row)
        splitter.addWidget(detail_card)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        self._stack.addWidget(splitter)

        # ---- empty state ---------------------------------------------------------
        self.empty = widgets.EmptyState("doc.text", strings.HISTORY_EMPTY, strings.HISTORY_EMPTY_HINT)
        self.empty_title = self.empty.title
        self.empty_hint = self.empty.hint
        self._stack.addWidget(self.empty)

        self.refresh()

    # ---- data ------------------------------------------------------------------

    def refresh(self) -> None:
        query = self.search_box.text().strip()
        entries = history.search(limit=_SEARCH_LIMIT, query=query)
        self._entries = {e["id"]: e for e in entries}

        self.results_list.blockSignals(True)
        self.results_list.clear()
        for e in entries:
            body = e.get("text") or e.get("raw_text") or ""
            first_line = body.splitlines()[0] if body else ""
            date = _format_created_at(e["created_at"])
            item = QListWidgetItem(f"{date}  —  {first_line}")
            item.setData(_ROLE_ID, e["id"])
            item.setData(widgets.ROLE_META, f"{date}  ·  {strings.history_source_label(e.get('source', ''))}")
            item.setData(widgets.ROLE_MAIN, first_line)
            self.results_list.addItem(item)
        self.results_list.blockSignals(False)

        if entries:
            self._stack.setCurrentIndex(0)
            self.results_list.setCurrentRow(0)
        else:
            self._selected_id = None
            self.detail_view.setPlainText(strings.HISTORY_EMPTY)
            self.meta_label.setText("")
            self._set_actions_enabled(False)
            self._update_retry_row()
            self._show_empty(searching=bool(query))

    def _show_empty(self, searching: bool) -> None:
        self.empty.set_text(
            strings.HISTORY_NO_RESULTS if searching else strings.HISTORY_EMPTY,
            "" if searching else strings.HISTORY_EMPTY_HINT,
        )
        self._stack.setCurrentIndex(1)

    def resizeEvent(self, event) -> None:  # noqa: N802 -- Qt override
        super().resizeEvent(event)
        wide = event.size().width() >= _SIDE_BY_SIDE_WIDTH
        want = Qt.Orientation.Horizontal if wide else Qt.Orientation.Vertical
        if self._splitter.orientation() != want:
            self._splitter.setOrientation(want)
            if wide:  # the list keeps a readable width, the text takes the rest
                side = max(240, int(event.size().width() * 0.38))
                self._splitter.setSizes([side, max(1, event.size().width() - side)])
            else:
                self._splitter.setSizes([1, 1])
        self._apply_density()

    def _apply_density(self) -> None:
        """A short stacked page gives the list less room, so the text stays readable above the retry row."""
        compact = (
            self._retry_enabled
            and self._splitter.orientation() == Qt.Orientation.Vertical
            and self.height() < _COMPACT_HEIGHT
        )
        self._list_card.setMinimumHeight(84 if compact else 130)
        self._detail_layout.setContentsMargins(18, 8 if compact else 14, 18, 8 if compact else 14)
        self._detail_layout.setSpacing(6 if compact else 10)

    def _set_actions_enabled(self, enabled: bool) -> None:
        for btn in (self.copy_btn, self.raw_toggle_btn, self.export_btn, self.delete_btn):
            btn.setEnabled(enabled)

    def _on_search_changed(self, _text: str) -> None:
        self.refresh()

    def _on_row_changed(self, row: int) -> None:
        if row < 0:
            self._selected_id = None
            self.detail_view.setPlainText("")
            self.meta_label.setText("")
            self._set_actions_enabled(False)
            self._update_retry_row()
            return
        item = self.results_list.item(row)
        self._selected_id = item.data(_ROLE_ID)
        if self._message and self._message[0] != self._selected_id:
            self._message = None
        self._set_actions_enabled(True)
        self._update_detail_view()
        self._update_retry_row()

    def _on_raw_toggled(self, checked: bool) -> None:
        self._showing_raw = checked
        self._update_detail_view()

    def _update_detail_view(self) -> None:
        if self._selected_id is None or self._selected_id not in self._entries:
            self.detail_view.setPlainText("")
            self.meta_label.setText("")
            return
        entry = self._entries[self._selected_id]
        text = entry["raw_text"] if self._showing_raw else entry["text"]
        self.detail_view.setPlainText(text or "")
        self.meta_label.setText(f"{_format_created_at(entry['created_at'])}  ·  {strings.history_meta(entry)}")

    # ---- actions -------------------------------------------------------------------

    def _copy_text(self) -> None:
        QApplication.clipboard().setText(self.detail_view.toPlainText())

    def delete_selected(self, confirm: bool = True) -> bool:
        """Delete the selected entry (asks first unless confirm=False). Returns whether it was deleted."""
        # Kept from before the question: a finished retry may move the selection meanwhile.
        target = self._selected_id
        if target is None:
            return False
        if confirm and not widgets.confirm_destructive(
            self, strings.HISTORY_CONFIRM_DELETE_TITLE, strings.HISTORY_CONFIRM_DELETE_TEXT
        ):
            return False
        row = self._row_of(target)
        history.delete_entry(target)
        self.refresh()
        if self.results_list.count():
            self.results_list.setCurrentRow(min(row, self.results_list.count() - 1))
        return True

    def export_selected(self, path: Optional[str] = None) -> Optional[Path]:
        """Save the shown text as a UTF-8 .txt file (asks where unless `path` is given)."""
        if self._selected_id is None:
            return None
        text = self.detail_view.toPlainText()  # before the dialog, like delete_selected
        if path is None:
            entry = self._entries.get(self._selected_id, {})
            stamp = (entry.get("created_at") or "")[:16].replace(":", "-").replace("T", " ")
            suggested = str(Path.home() / "Documents" / f"صاغي {stamp}.txt")
            path, _ = QFileDialog.getSaveFileName(self, strings.HISTORY_EXPORT_BUTTON, suggested, strings.HISTORY_EXPORT_FILTER)
            if not path:
                return None
        out = Path(path)
        if out.suffix.lower() != ".txt":
            out = out.with_suffix(".txt")
        out.write_text(text + "\n", encoding="utf-8")
        return out

    # ---- transcribe again ------------------------------------------------------------

    def set_retry_context(self, engine, settings_manager) -> None:
        self._engine = engine
        self._settings_manager = settings_manager
        self._update_retry_row()

    def set_retry_enabled(self, enabled: bool) -> None:
        self._retry_enabled = bool(enabled)
        self._update_retry_row()
        self._apply_density()

    def set_busy_check(self, check: Optional[Callable[[], bool]]) -> None:
        """`check()` is True while a dictation is recording/processing."""
        self._busy_check = check

    def retry_selected(self, language: str) -> bool:
        """Transcribe the selected entry's recording again. Returns whether it started."""
        if not self._retry_enabled or self._worker is not None or self._engine is None or self._settings_manager is None:
            return False
        entry_id = self._selected_id
        entry = self._entries.get(entry_id)
        if entry is None:
            return False
        if self._dictation_busy():
            self._say(entry_id, strings.HISTORY_RETRY_BUSY)
            return False
        path = history.recording_for(entry)
        if path is None or self._too_long(path):
            self._update_retry_row()
            return False
        cleanup_level = self._settings_manager.current.cleanup_level
        self._job = (entry_id, path, cleanup_level)
        self._message = None
        worker = _RetryWorker(self._engine, path, language, cleanup_level, parent=self)
        worker.finished_ok.connect(self._on_retry_finished)
        worker.failed.connect(self._on_retry_failed)
        worker.finished.connect(self._on_retry_thread_finished)
        self._worker = worker
        self._update_retry_row()
        worker.start()
        return True

    def shutdown(self) -> None:
        """Drop a running retry (app quit). Same steps as DictationController.stop()."""
        worker, self._worker, self._job = self._worker, None, None
        if worker is None:
            return
        for signal in (worker.finished_ok, worker.failed, worker.finished):
            try:
                signal.disconnect()
            except (RuntimeError, TypeError):
                pass
        if not worker.wait(300):
            worker.terminate()
            worker.wait(2000)

    def _dictation_busy(self) -> bool:
        if self._busy_check is None:
            return False
        try:
            return bool(self._busy_check())
        except Exception:  # noqa: BLE001 -- not knowing counts as busy
            logger.exception("Dictation busy check failed")
            return True

    @staticmethod
    def _too_long(path: Path) -> bool:
        try:
            import soundfile as sf

            return sf.info(str(path)).duration > _RETRY_MAX_S
        except Exception:  # noqa: BLE001 -- unreadable: the retry itself reports it
            logger.exception("Could not read the length of %s", path.name)
            return False

    def _say(self, entry_id: int, text: str, error: bool = False) -> None:
        self._message = (entry_id, text, error)
        self._update_retry_row()

    def _update_retry_row(self) -> None:
        # With the switch off nothing here runs, not even the search for a recording.
        self.retry_row.setVisible(self._retry_enabled)
        if not self._retry_enabled:
            return
        running = self._worker is not None
        entry = self._entries.get(self._selected_id)
        text, error, enabled = "", False, False
        if not running and entry is not None:
            path = history.recording_for(entry)
            if path is None:
                text = strings.HISTORY_RETRY_NO_RECORDING
            elif self._too_long(path):
                text = strings.HISTORY_RETRY_TOO_LONG
            else:
                enabled = self._engine is not None and self._settings_manager is not None
                if self._message and self._message[0] == entry["id"]:
                    text, error = self._message[1], self._message[2]
        self.retry_btn.setText(strings.HISTORY_RETRY_RUNNING if running else strings.HISTORY_RETRY_BUTTON + _MENU_MARK)
        self.retry_btn.setEnabled(enabled)
        name = "errorText" if error else "secondaryText"
        if self.retry_status.objectName() != name:
            self.retry_status.setObjectName(name)
            self.retry_status.style().unpolish(self.retry_status)
            self.retry_status.style().polish(self.retry_status)
        self.retry_status.setText(text)

    def _on_retry_finished(self, result) -> None:
        if self._job is None:
            return
        entry_id, path, cleanup_level = self._job
        try:
            original = history.get_entry(entry_id)
            if original is None:
                return  # deleted while we worked: do not bring its speech back
            text = (result.text or "").strip()
            if not text:
                self._say(entry_id, strings.HISTORY_RETRY_EMPTY)
                return
            if text == (original["text"] or "").strip():
                self._say(entry_id, strings.HISTORY_RETRY_SAME)
                return
            new = history.add_entry(
                source="retry",
                language=result.language,
                cleanup_level=cleanup_level,
                duration_s=result.duration_s,
                inference_s=result.inference_s,
                raw_text=result.raw_text,
                text=result.text,
                audio_filename=path.name,
            )
            self._show_new_entry(new["id"], after=entry_id)
        except Exception:  # noqa: BLE001
            logger.exception("Could not save the new transcription")
            self._say(entry_id, strings.HISTORY_RETRY_FAILED, error=True)

    def _on_retry_failed(self) -> None:
        if self._job is not None:
            self._say(self._job[0], strings.HISTORY_RETRY_FAILED, error=True)

    def _on_retry_thread_finished(self) -> None:
        worker = self.sender() or self._worker
        if worker is not None:
            worker.deleteLater()
        self._worker = None
        self._job = None
        self._update_retry_row()

    def _row_of(self, entry_id: Optional[int]) -> int:
        for row in range(self.results_list.count()):
            if self.results_list.item(row).data(_ROLE_ID) == entry_id:
                return row
        return -1

    def _show_new_entry(self, new_id: int, after: int) -> None:
        """Reload the list; move to the new row only if the user is still on the old one."""
        selected = self._selected_id
        list_scroll = self.results_list.verticalScrollBar().value()
        text_scroll = self.detail_view.verticalScrollBar().value()
        self.refresh()
        row = self._row_of(new_id) if selected == after else -1
        if row < 0:
            row = self._row_of(selected)  # -1 also when a search hides the new row
            if row >= 0:
                self.results_list.setCurrentRow(row)
                self.results_list.verticalScrollBar().setValue(list_scroll)
                self.detail_view.verticalScrollBar().setValue(text_scroll)
            return
        self.results_list.setCurrentRow(row)
