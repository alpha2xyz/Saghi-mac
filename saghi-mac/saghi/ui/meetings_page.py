"""
Meetings page: an inbox of imported recordings, a meeting view with its
timestamped lines, line correction, search across all meetings, export
(Markdown / RTL HTML) and delete.

Import runs on a QThread (MeetingImportWorker) and never on the UI thread;
the worker waits while a dictation is in progress (see meetings.importer).
Corrections are saved to `edited_text`; the learning dictionary
(`saghi.vocab_store.learn`) is called only if that module exists.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..meetings import export, importer, store
from . import strings, widgets

logger = logging.getLogger("saghi.ui.meetings_page")

_ROLE_ID = Qt.ItemDataRole.UserRole


class MeetingImportWorker(QThread):
    progress = Signal(float)
    finished_ok = Signal(int)  # meeting id
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, engine, source: str, is_dictating, cancel_event: threading.Event, chunk_s=None, parent=None):
        super().__init__(parent)
        self._engine = engine
        self._source = source
        self._is_dictating = is_dictating
        self._cancel = cancel_event
        self._chunk_s = chunk_s

    def run(self) -> None:  # noqa: N802 -- QThread override
        try:
            mid = importer.import_recording(
                self._engine, Path(self._source),
                is_dictating=self._is_dictating, cancel=self._cancel,
                on_progress=self.progress.emit, chunk_s=self._chunk_s,
            )
            self.finished_ok.emit(mid)
        except importer.ImportCancelled:
            self.cancelled.emit()
        except Exception as exc:  # noqa: BLE001 -- shown to the user
            logger.exception("Meeting import failed")
            self.failed.emit(str(exc))


def _local_date(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return strings.isolate_ltr(dt.strftime("%Y-%m-%d %H:%M"))
    except (ValueError, TypeError):
        return strings.isolate_ltr(iso)


class MeetingsPage(QWidget):
    def __init__(self, engine, parent=None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._busy_check: Optional[Callable[[], bool]] = None
        self._worker: Optional[MeetingImportWorker] = None
        self._cancel_event = threading.Event()
        self._meeting_id: Optional[int] = None
        self._segments: dict[int, dict] = {}
        self._editing_id: Optional[int] = None
        self._chunk_s: Optional[float] = None  # tests force small chunks
        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 0, 24, 16)
        self.stack = QStackedWidget()
        root.addWidget(self.stack)
        self.stack.addWidget(self._build_list_view())
        self.stack.addWidget(self._build_meeting_view())

    # ---- public hooks -------------------------------------------------------
    def set_busy_check(self, check: Optional[Callable[[], bool]]) -> None:
        self._busy_check = check

    def _dictating(self) -> bool:
        try:
            return bool(self._busy_check and self._busy_check())
        except Exception:  # noqa: BLE001
            return False

    # ---- list view ----------------------------------------------------------
    def _build_list_view(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)

        top = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(strings.MEETINGS_SEARCH_PLACEHOLDER)
        self.search_box.setClearButtonEnabled(True)
        self.search_box.textChanged.connect(self._on_search_changed)
        top.addWidget(self.search_box, 1)
        self.import_button = QPushButton(strings.MEETINGS_IMPORT_BUTTON)
        self.import_button.setObjectName("primaryButton")
        self.import_button.clicked.connect(self._pick_file)
        top.addWidget(self.import_button)
        v.addLayout(top)

        self.import_status = QFrame()
        sv = QHBoxLayout(self.import_status)
        sv.setContentsMargins(0, 0, 0, 0)
        self.import_label = QLabel(strings.MEETINGS_IMPORTING)
        sv.addWidget(self.import_label)
        self.import_bar = QProgressBar()
        self.import_bar.setRange(0, 100)
        sv.addWidget(self.import_bar, 1)
        self.cancel_button = QPushButton(strings.MEETINGS_CANCEL_IMPORT)
        self.cancel_button.clicked.connect(self.cancel_import)
        sv.addWidget(self.cancel_button)
        self.import_status.setVisible(False)
        v.addWidget(self.import_status)

        self.error_label = widgets.label("", "secondaryText", wrap=True)
        self.error_label.setVisible(False)
        v.addWidget(self.error_label)

        self.list = QListWidget()
        self.list.itemClicked.connect(self._on_list_clicked)
        v.addWidget(self.list, 1)

        self.empty_label = widgets.label(
            f"{strings.MEETINGS_EMPTY}\n{strings.MEETINGS_EMPTY_HINT}\n{strings.MEETINGS_DROP_HINT}", "secondaryText", wrap=True
        )
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.empty_label)
        return w

    def refresh(self) -> None:
        self.list.clear()
        query = self.search_box.text().strip()
        if query:
            hits = store.search(query)
            for h in hits:
                item = QListWidgetItem(
                    f"{h['meeting_title']}  ·  {strings.isolate_ltr(export.mmss(h['start_s']))}\n{h['text']}"
                )
                item.setData(_ROLE_ID, (h["meeting_id"], h["segment_id"]))
                self.list.addItem(item)
            self.empty_label.setText(strings.MEETINGS_NO_RESULTS)
            self.empty_label.setVisible(not hits)
            return
        meetings = store.list_meetings()
        for m in meetings:
            meta = strings.meetings_row_meta(_local_date(m["created_at"]), m["duration_s"], m["status"])
            item = QListWidgetItem(f"{m['title']}\n{meta}")
            item.setData(_ROLE_ID, (m["id"], None))
            self.list.addItem(item)
        self.empty_label.setText(
            f"{strings.MEETINGS_EMPTY}\n{strings.MEETINGS_EMPTY_HINT}\n{strings.MEETINGS_DROP_HINT}"
        )
        self.empty_label.setVisible(not meetings)

    def _on_search_changed(self, _text: str) -> None:
        self.stack.setCurrentIndex(0)
        self.refresh()

    def _on_list_clicked(self, item: QListWidgetItem) -> None:
        mid, seg_id = item.data(_ROLE_ID)
        self.open_meeting(mid, jump_to_segment=seg_id)

    # ---- import ---------------------------------------------------------------
    def _pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, strings.MEETINGS_IMPORT_DIALOG, "", strings.MEETINGS_IMPORT_FILTER
        )
        if path:
            self.start_import(path)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 -- Qt override
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 -- Qt override
        urls = event.mimeData().urls()
        if urls:
            self.start_import(urls[0].toLocalFile())

    def start_import(self, path: str) -> bool:
        """Start importing `path` in the background. Returns False if refused."""
        if self._worker is not None and self._worker.isRunning():
            self._show_error(strings.MEETINGS_BUSY_IMPORT)
            return False
        if self._dictating():
            self._show_error(strings.MEETINGS_BUSY_DICTATION)
            return False
        self.error_label.setVisible(False)
        self._cancel_event = threading.Event()
        self._worker = MeetingImportWorker(
            self._engine, path, self._dictating, self._cancel_event, chunk_s=self._chunk_s, parent=self
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_import_done)
        self._worker.cancelled.connect(self._on_import_cancelled)
        self._worker.failed.connect(self._on_import_failed)
        self.import_bar.setValue(0)
        self.import_status.setVisible(True)
        self.import_button.setEnabled(False)
        self._worker.start()
        return True

    def cancel_import(self) -> None:
        self._cancel_event.set()

    def _on_progress(self, percent: float) -> None:
        self.import_bar.setValue(int(percent))
        self.import_label.setText(
            strings.MEETINGS_WAITING_DICTATION if self._dictating() else strings.MEETINGS_IMPORTING
        )

    def _import_finished_ui(self) -> None:
        self.import_status.setVisible(False)
        self.import_button.setEnabled(True)

    def _on_import_done(self, meeting_id: int) -> None:
        self._import_finished_ui()
        self.search_box.clear()
        self.refresh()
        self.open_meeting(meeting_id)

    def _on_import_cancelled(self) -> None:
        self._import_finished_ui()
        self.refresh()

    def _on_import_failed(self, message: str) -> None:
        self._import_finished_ui()
        self._show_error(strings.MEETINGS_IMPORT_ERROR_PREFIX + message)
        self.refresh()

    def _show_error(self, text: str) -> None:
        self.error_label.setText(text)
        self.error_label.setVisible(True)

    def wait_for_import(self, timeout_ms: int = 600000) -> None:
        if self._worker is not None:
            self._worker.wait(timeout_ms)

    # ---- meeting view -----------------------------------------------------------
    def _build_meeting_view(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        bar = QHBoxLayout()
        back = QPushButton(strings.MEETINGS_BACK)
        back.clicked.connect(self.show_list)
        bar.addWidget(back)
        self.meeting_title = widgets.label("", "dropTitle")
        bar.addWidget(self.meeting_title, 1)
        self.md_button = QPushButton(strings.MEETINGS_EXPORT_MD)
        self.md_button.clicked.connect(lambda: self._export("md"))
        bar.addWidget(self.md_button)
        self.html_button = QPushButton(strings.MEETINGS_EXPORT_HTML)
        self.html_button.clicked.connect(lambda: self._export("html"))
        bar.addWidget(self.html_button)
        self.delete_button = QPushButton(strings.MEETINGS_DELETE)
        self.delete_button.setObjectName("dangerButton")
        self.delete_button.clicked.connect(self._delete_meeting)
        bar.addWidget(self.delete_button)
        v.addLayout(bar)
        v.addWidget(widgets.label(strings.MEETINGS_EDIT_HINT, "secondaryText"))

        self.lines = QListWidget()
        self.lines.setWordWrap(True)
        self.lines.itemClicked.connect(self._on_line_clicked)
        v.addWidget(self.lines, 1)

        self.editor_box = QFrame()
        ev = QVBoxLayout(self.editor_box)
        ev.setContentsMargins(0, 0, 0, 0)
        self.editor = QPlainTextEdit()
        self.editor.setMaximumHeight(90)
        ev.addWidget(self.editor)
        row = QHBoxLayout()
        self.save_button = QPushButton(strings.MEETINGS_EDIT_SAVE)
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self.save_edit)
        row.addWidget(self.save_button)
        self.reset_button = QPushButton(strings.MEETINGS_EDIT_RESET)
        self.reset_button.clicked.connect(self.reset_edit)
        row.addWidget(self.reset_button)
        cancel = QPushButton(strings.MEETINGS_EDIT_CANCEL)
        cancel.clicked.connect(self._close_editor)
        row.addWidget(cancel)
        row.addStretch()
        ev.addLayout(row)
        self.editor_box.setVisible(False)
        v.addWidget(self.editor_box)
        return w

    def show_list(self) -> None:
        self._close_editor()
        self.stack.setCurrentIndex(0)
        self.refresh()

    def _line_text(self, seg: dict) -> str:
        mark = ""
        if seg["flags"]:
            mark = strings.MEETINGS_FLAG_MARK + " "
        return f"{strings.isolate_ltr(export.mmss(seg['start_s']))}   {mark}{store.effective_text(seg)}"

    def _flag_tooltip(self, seg: dict) -> str:
        return "، ".join(strings.MEETINGS_FLAG_LABELS.get(f, f) for f in seg["flags"])

    def open_meeting(self, meeting_id: int, jump_to_segment: Optional[int] = None) -> None:
        meeting = store.get_meeting(meeting_id)
        if meeting is None:
            return
        self._meeting_id = meeting_id
        self._close_editor()
        self.meeting_title.setText(meeting["title"])
        self.lines.clear()
        self._segments = {}
        target = None
        for seg in store.list_segments(meeting_id):
            self._segments[seg["id"]] = seg
            item = QListWidgetItem(self._line_text(seg))
            item.setData(_ROLE_ID, seg["id"])
            if seg["flags"]:
                item.setToolTip(self._flag_tooltip(seg))
            self.lines.addItem(item)
            if seg["id"] == jump_to_segment:
                target = item
        self.stack.setCurrentIndex(1)
        if target is not None:
            self.lines.setCurrentItem(target)
            self.lines.scrollToItem(target, QListWidget.ScrollHint.PositionAtCenter)

    def _on_line_clicked(self, item: QListWidgetItem) -> None:
        self.begin_edit(item.data(_ROLE_ID))

    # ---- editing ------------------------------------------------------------------
    def begin_edit(self, segment_id: int) -> None:
        seg = self._segments.get(segment_id)
        if seg is None:
            return
        self._editing_id = segment_id
        self.editor.setPlainText(store.effective_text(seg))
        self.editor_box.setVisible(True)
        self.reset_button.setVisible(seg["edited_text"] is not None)
        self.editor.setFocus()

    def _close_editor(self) -> None:
        self._editing_id = None
        self.editor_box.setVisible(False)

    def _refresh_line(self, segment_id: int) -> None:
        seg = store.get_segment(segment_id)
        self._segments[segment_id] = seg
        for i in range(self.lines.count()):
            item = self.lines.item(i)
            if item.data(_ROLE_ID) == segment_id:
                item.setText(self._line_text(seg))

    def save_edit(self) -> None:
        sid = self._editing_id
        if sid is None:
            return
        seg = self._segments[sid]
        before = store.effective_text(seg)
        after = self.editor.toPlainText().strip()
        if not after or after == before:
            self._close_editor()
            return
        store.update_segment_edit(sid, after)
        try:
            from .. import vocab_store  # built by another feature; optional here
        except ImportError:
            vocab_store = None
        if vocab_store is not None:
            try:
                vocab_store.learn(before, after, self._meeting_id, sid)
            except Exception:  # noqa: BLE001 -- learning must never block saving a correction
                logger.exception("vocab_store.learn failed")
        self._refresh_line(sid)
        self._close_editor()

    def reset_edit(self) -> None:
        sid = self._editing_id
        if sid is None:
            return
        store.update_segment_edit(sid, None)
        self._refresh_line(sid)
        self._close_editor()

    # ---- export / delete -----------------------------------------------------------
    def _export(self, kind: str) -> None:
        meeting = store.get_meeting(self._meeting_id) if self._meeting_id else None
        if meeting is None:
            return
        flt = strings.MEETINGS_EXPORT_MD_FILTER if kind == "md" else strings.MEETINGS_EXPORT_HTML_FILTER
        path, _ = QFileDialog.getSaveFileName(self, "", f"{meeting['title']}.{kind}", flt)
        if path:
            self.export_to(kind, path)

    def export_to(self, kind: str, path: str) -> None:
        meeting = store.get_meeting(self._meeting_id)
        segs = store.list_segments(self._meeting_id)
        text = export.to_markdown(meeting, segs) if kind == "md" else export.to_html(meeting, segs)
        Path(path).write_text(text, encoding="utf-8")

    def _delete_meeting(self) -> None:
        if self._meeting_id is None:
            return
        if widgets.confirm_destructive(self, strings.MEETINGS_CONFIRM_DELETE_TITLE, strings.MEETINGS_CONFIRM_DELETE_TEXT):
            self.delete_current()

    def delete_current(self) -> None:
        if self._meeting_id is not None:
            store.delete_meeting(self._meeting_id)
            self._meeting_id = None
        self.show_list()
