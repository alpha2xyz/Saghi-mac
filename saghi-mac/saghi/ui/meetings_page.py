"""
Meetings page: an inbox of imported recordings, a meeting view with its
timestamped lines, line correction, search across all meetings, export
(Markdown / RTL HTML) and delete.

Layout (docs/UI_DESIGN.md): the page's toolbar strip (`self.bar`) carries
«استيراد» while the list shows, and back / title / write minutes / export /
delete while a meeting is open. The actions are plain icon buttons.

Import runs on a QThread (MeetingImportWorker) and never on the UI thread;
the worker waits while a dictation is in progress (see meetings.importer).
Corrections are saved to `edited_text`; the learning dictionary
(`saghi.vocab_store.learn`) is called only if that module exists.
"""

from __future__ import annotations

import html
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
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QTextBrowser,
    QToolButton,
    QMenu,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..meetings import export, importer, store
from . import strings, theme, widgets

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


class MinutesWorker(QThread):
    """Writes a meeting's minutes with the local model, off the UI thread."""

    done = Signal(int)
    unavailable = Signal()
    failed = Signal(str)

    def __init__(self, meeting_id: int, parent=None):
        super().__init__(parent)
        self._meeting_id = meeting_id

    def run(self) -> None:  # noqa: N802 -- QThread override
        from ..meetings import notes

        try:
            notes.write_minutes(self._meeting_id)
            self.done.emit(self._meeting_id)
        except notes.MinutesUnavailable:
            self.unavailable.emit()
        except Exception as exc:  # noqa: BLE001 -- shown to the user
            logger.exception("Writing minutes failed")
            self.failed.emit(str(exc))


def _local_dt(iso: str):
    try:
        dt = datetime.fromisoformat(iso)
        return dt.astimezone() if dt.tzinfo is not None else dt
    except (ValueError, TypeError):
        return None


def _day_heading(dt, today=None) -> str:
    """«اليوم», «أمس» or the date: the list is grouped under these headings."""
    if dt is None:
        return strings.MEETINGS_DAY_UNKNOWN
    today = today or datetime.now().date()
    days = (today - dt.date()).days
    if days == 0:
        return strings.MEETINGS_DAY_TODAY
    if days == 1:
        return strings.MEETINGS_DAY_YESTERDAY
    return strings.isolate_ltr(dt.strftime("%Y-%m-%d"))


def _local_date(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return strings.isolate_ltr(dt.strftime("%Y-%m-%d %H:%M"))
    except (ValueError, TypeError):
        return strings.isolate_ltr(iso)


class MeetingsPage(QWidget):
    # A correction may have added a dictionary suggestion (the sidebar counts them).
    changed = Signal()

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

        self._build_bar()
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 8, 24, 16)
        self.stack = QStackedWidget()
        root.addWidget(self.stack)
        self.stack.addWidget(self._build_list_view())
        self.stack.addWidget(self._build_meeting_view())
        self.stack.currentChanged.connect(lambda _i: self._sync_bar())
        self._sync_bar()

    # ---- toolbar strip (shown by the window beside the sidebar toggle) ---------
    def _build_bar(self) -> None:
        self.bar = widgets.PageBar(strings.NAV_MEETINGS)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        # "Back" points to where the list came from: the right in an RTL window.
        self.back_button = widgets.IconButton("chevron.right" if rtl else "chevron.left", strings.MEETINGS_BACK)
        self.back_button.clicked.connect(self.show_list)
        self.bar.add_leading(self.back_button)

        self.import_button = widgets.IconButton("square.and.arrow.down", strings.MEETINGS_IMPORT_BUTTON, text=strings.MEETINGS_IMPORT_SHORT)
        self.import_button.clicked.connect(self._pick_file)
        self.bar.add(self.import_button)

        self.minutes_button = QPushButton(strings.MEETINGS_MINUTES_BUTTON)
        self.minutes_button.clicked.connect(self.write_minutes)
        self.bar.add(self.minutes_button)

        self.share_button = widgets.IconButton("square.and.arrow.up", strings.MEETINGS_EXPORT_TIP)
        self.share_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.share_button)
        self.md_action = menu.addAction(strings.MEETINGS_EXPORT_MD, lambda: self._export("md"))
        self.html_action = menu.addAction(strings.MEETINGS_EXPORT_HTML, lambda: self._export("html"))
        self.share_button.setMenu(menu)
        self.bar.add(self.share_button)

        self.delete_button = widgets.IconButton("trash", strings.MEETINGS_DELETE)
        self.delete_button.clicked.connect(self._delete_meeting)
        self.bar.add(self.delete_button)

    def _sync_bar(self) -> None:
        """The strip follows the view: import for the list, the meeting's own actions when one is open."""
        in_meeting = self.stack.currentIndex() == 1
        self.back_button.setVisible(in_meeting)
        self.import_button.setVisible(not in_meeting)
        for b in (self.minutes_button, self.share_button, self.delete_button):
            b.setVisible(in_meeting)
        title = strings.NAV_MEETINGS
        if in_meeting and self._meeting_id is not None:
            meeting = store.get_meeting(self._meeting_id)
            title = meeting["title"] if meeting else title
        self.bar.set_title(title)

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
        v.setSpacing(10)

        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(strings.MEETINGS_SEARCH_PLACEHOLDER)
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setMaximumWidth(360)
        self.search_box.textChanged.connect(self._on_search_changed)
        v.addWidget(self.search_box)

        self.import_status = QFrame()
        sv = QHBoxLayout(self.import_status)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(10)
        self.import_label = widgets.label(strings.MEETINGS_IMPORTING, "rowTitle")
        sv.addWidget(self.import_label)
        self.import_bar = QProgressBar()
        self.import_bar.setRange(0, 100)
        self.import_bar.setTextVisible(False)  # the percent sits in the label: Qt clips it inside a thin bar
        sv.addWidget(self.import_bar, 1)
        self.cancel_button = QPushButton(strings.MEETINGS_CANCEL_IMPORT)
        self.cancel_button.clicked.connect(self.cancel_import)
        sv.addWidget(self.cancel_button)
        self.import_status.setVisible(False)
        v.addWidget(self.import_status)

        self.error_label = widgets.label("", "errorText", wrap=True)
        self.error_label.setVisible(False)
        v.addWidget(self.error_label)

        # The meetings (or the search hits) in a card; the empty state takes its place.
        self.list_card = widgets.SettingsCard()
        self.list_card.layout().setContentsMargins(6, 6, 6, 6)
        self.list = QListWidget()
        self.list.setObjectName("historyList")
        self.list.setItemDelegate(widgets.TwoLineDelegate(self.list, accent_selection=False))
        self.list.setMouseTracking(True)
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(self._on_list_clicked)
        self.list_card.layout().addWidget(self.list)
        v.addWidget(self.list_card, 1)

        empty_import = QPushButton(strings.MEETINGS_IMPORT_BUTTON)
        empty_import.setObjectName("primaryButton")
        empty_import.clicked.connect(self._pick_file)
        self._empty_import = empty_import
        self.empty_state = widgets.EmptyState("person.2", strings.MEETINGS_EMPTY, strings.MEETINGS_EMPTY_HINT, empty_import)
        self.empty_label = self.empty_state.title  # the sentence shown when there is nothing to list
        self.empty_state.setVisible(False)
        v.addWidget(self.empty_state, 1)
        return w

    def _show_rows(self, has_rows: bool, searching: bool) -> None:
        self.list_card.setVisible(has_rows)
        self.empty_state.setVisible(not has_rows)
        if searching:
            self.empty_state.set_text(strings.MEETINGS_NO_RESULTS)
        else:
            self.empty_state.set_text(strings.MEETINGS_EMPTY, strings.MEETINGS_EMPTY_HINT)
        self._empty_import.setVisible(not searching)

    def refresh(self) -> None:
        self.list.clear()
        query = self.search_box.text().strip()
        if query:
            hits = store.search(query)
            for h in hits:
                when = strings.isolate_ltr(export.mmss(h["start_s"]))
                item = QListWidgetItem(f"{h['meeting_title']}  ·  {when}\n{h['text']}")
                item.setData(_ROLE_ID, (h["meeting_id"], h["segment_id"]))
                item.setData(widgets.ROLE_MAIN, h["text"])
                item.setData(widgets.ROLE_META, f"{h['meeting_title']}  ·  {when}")
                self.list.addItem(item)
            self._show_rows(bool(hits), searching=True)
            return
        meetings = store.list_meetings()
        heading = None
        for m in meetings:
            dt = _local_dt(m["created_at"])
            day = _day_heading(dt)
            if day != heading:
                heading = day
                head = QListWidgetItem(day)
                head.setFlags(Qt.ItemFlag.NoItemFlags)  # a group title, not a meeting
                head.setData(widgets.ROLE_HEADING, True)
                head.setData(widgets.ROLE_MAIN, day)
                self.list.addItem(head)
            when = strings.isolate_ltr(dt.strftime("%H:%M")) if dt else ""
            meta = strings.meetings_row_meta(when, m["duration_s"], m["status"])
            item = QListWidgetItem(f"{m['title']}\n{meta}")
            item.setData(_ROLE_ID, (m["id"], None))
            item.setData(widgets.ROLE_MAIN, m["title"])
            item.setData(widgets.ROLE_META, meta)
            self.list.addItem(item)
        self._show_rows(bool(meetings), searching=False)

    def _on_search_changed(self, _text: str) -> None:
        self.stack.setCurrentIndex(0)
        self.refresh()

    def _on_list_clicked(self, item: QListWidgetItem) -> None:
        if item.data(_ROLE_ID) is None:  # day heading
            return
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
        self._empty_import.setEnabled(False)
        self._worker.start()
        return True

    def cancel_import(self) -> None:
        self._cancel_event.set()

    def _on_progress(self, percent: float) -> None:
        self.import_bar.setValue(int(percent))
        text = strings.MEETINGS_WAITING_DICTATION if self._dictating() else strings.MEETINGS_IMPORTING
        self.import_label.setText(f"{text} {int(percent)}%")

    def _import_finished_ui(self) -> None:
        self.import_status.setVisible(False)
        self.import_button.setEnabled(True)
        self._empty_import.setEnabled(True)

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
        v.setSpacing(10)
        # Summary and transcript are two tabs, as in most meeting apps: each
        # gets the full height instead of sharing it.
        self.tabs = widgets.Segmented()
        self.tabs.addTab(strings.MEETINGS_TAB_SUMMARY)
        self.tabs.addTab(strings.MEETINGS_TAB_TRANSCRIPT)
        v.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignHCenter)
        self.tab_stack = QStackedWidget()
        self.tabs.currentChanged.connect(self.tab_stack.setCurrentIndex)
        v.addWidget(self.tab_stack, 1)

        # ---- summary tab ----
        summary = QWidget()
        sv = QVBoxLayout(summary)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(8)
        self.minutes_status = widgets.label("", "pageCaption", wrap=True)
        self.minutes_status.setVisible(False)
        sv.addWidget(self.minutes_status)
        self.minutes_card = widgets.SettingsCard()
        self.minutes_card.layout().setContentsMargins(14, 10, 14, 10)
        self.minutes_view = QTextBrowser()
        self.minutes_view.setObjectName("cardText")
        self.minutes_view.setFrameShape(QFrame.Shape.NoFrame)
        self.minutes_view.setOpenLinks(False)
        self.minutes_view.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.minutes_view.anchorClicked.connect(lambda url: self._on_minutes_link(url.toString()))
        self.minutes_card.layout().addWidget(self.minutes_view)
        self.minutes_card.setVisible(False)
        sv.addWidget(self.minutes_card, 1)
        self.minutes_none = widgets.EmptyState("doc.text", strings.MEETINGS_MINUTES_NONE_TITLE, strings.MEETINGS_MINUTES_NONE_YET)
        self.minutes_empty = self.minutes_none.hint  # the sentence shown while there are no minutes
        sv.addWidget(self.minutes_none, 1)
        self.tab_stack.addWidget(summary)

        # ---- transcript tab ----
        transcript = QWidget()
        tv = QVBoxLayout(transcript)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(8)
        lines_card = widgets.SettingsCard()
        lines_card.layout().setContentsMargins(6, 6, 6, 6)
        self.lines = QListWidget()
        self.lines.setObjectName("cardList")
        self.lines.setWordWrap(True)
        self.lines.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.lines.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lines.itemClicked.connect(self._on_line_clicked)
        lines_card.layout().addWidget(self.lines)
        tv.addWidget(lines_card, 1)
        self.edit_hint = widgets.label(strings.MEETINGS_EDIT_HINT, "pageCaption", wrap=True)
        tv.addWidget(self.edit_hint)

        self.editor_box = QFrame()
        ev = QVBoxLayout(self.editor_box)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.setSpacing(8)
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("lineEditor")
        self.editor.setMaximumHeight(84)
        ev.addWidget(self.editor)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.save_button = QPushButton(strings.MEETINGS_EDIT_SAVE)
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self.save_edit)
        row.addWidget(self.save_button)
        cancel = QPushButton(strings.MEETINGS_EDIT_CANCEL)
        cancel.clicked.connect(self._close_editor)
        row.addWidget(cancel)
        row.addStretch()
        self.reset_button = QPushButton(strings.MEETINGS_EDIT_RESET)
        self.reset_button.clicked.connect(self.reset_edit)
        row.addWidget(self.reset_button)
        ev.addLayout(row)
        self.editor_box.setVisible(False)
        tv.addWidget(self.editor_box)
        self.tab_stack.addWidget(transcript)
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
        has_minutes = self._show_minutes()
        self.tabs.setCurrentIndex(0 if has_minutes and target is None else 1)
        self.stack.setCurrentIndex(1)
        self._sync_bar()
        if target is not None:
            self.lines.setCurrentItem(target)
            self.lines.scrollToItem(target, QListWidget.ScrollHint.PositionAtCenter)

    # ---- minutes ---------------------------------------------------------

    def _show_minutes(self) -> bool:
        saved = store.get_notes(self._meeting_id) if self._meeting_id else None
        self.minutes_card.setVisible(bool(saved))
        self.minutes_none.setVisible(not saved)
        # The page's main action while there are no minutes; a plain button once there are.
        self.minutes_button.setObjectName("" if saved else "primaryButton")
        self.minutes_button.setText(strings.MEETINGS_MINUTES_REDO if saved else strings.MEETINGS_MINUTES_BUTTON)
        self.minutes_button.style().unpolish(self.minutes_button)
        self.minutes_button.style().polish(self.minutes_button)
        if not saved:
            self.minutes_view.clear()
            return False
        t = theme.tokens()
        segs = list(self._segments.values())
        parts = []
        for title, rows in export.minutes_items(saved["minutes"], segs):
            parts.append(f'<h4 style="margin:12px 0 4px 0; color:{t.text_secondary}">{html.escape(title)}</h4>')
            for text, start, seg_id in rows:
                link = (
                    f'&nbsp;&nbsp;<a href="seg:{seg_id}" style="color:{t.accent}; text-decoration:none">{export.mmss(start)}</a>'
                    if seg_id is not None else ""
                )
                # Plain "•" lines: Qt's <ul> puts the bullet on its own line in RTL.
                parts.append(f'<p style="margin:5px 0">•&nbsp;{html.escape(text)}{link}</p>')
        rejected = len(saved["minutes"].get("rejected") or [])
        if rejected:
            parts.append(
                f'<p style="margin:14px 0 0 0; color:{t.text_secondary}">{html.escape(strings.meetings_minutes_rejected(rejected))}</p>'
            )
        if not parts:
            parts.append(f"<p>{html.escape(strings.MEETINGS_MINUTES_EMPTY)}</p>")
        self.minutes_view.setHtml("".join(parts))
        return True

    def restyle(self) -> None:
        """Light/dark changed: the minutes carry their colours inline."""
        if self._meeting_id is not None and self.stack.currentIndex() == 1:
            self._show_minutes()

    def _on_minutes_link(self, href: str) -> None:
        if not href.startswith("seg:"):
            return
        seg_id = int(href[4:])
        for i in range(self.lines.count()):
            item = self.lines.item(i)
            if item.data(_ROLE_ID) == seg_id:
                self.tabs.setCurrentIndex(1)  # the line lives on the transcript tab
                self.lines.setCurrentItem(item)
                self.lines.scrollToItem(item, QListWidget.ScrollHint.PositionAtCenter)
                return

    def write_minutes(self) -> None:
        if self._meeting_id is None or getattr(self, "_minutes_worker", None) is not None:
            return
        self.minutes_button.setEnabled(False)
        self.tabs.setCurrentIndex(0)
        self.minutes_status.setText(strings.MEETINGS_MINUTES_WORKING)
        self.minutes_status.setVisible(True)
        worker = MinutesWorker(self._meeting_id, self)
        worker.done.connect(self._on_minutes_done)
        worker.unavailable.connect(lambda: self._minutes_finished(strings.MEETINGS_MINUTES_NO_MODEL))
        worker.failed.connect(lambda msg: self._minutes_finished(strings.MEETINGS_MINUTES_FAILED))
        worker.finished.connect(worker.deleteLater)
        self._minutes_worker = worker
        worker.start()

    def _minutes_finished(self, status: str) -> None:
        self._minutes_worker = None
        self.minutes_button.setEnabled(True)
        self.minutes_status.setText(status)
        self.minutes_status.setVisible(bool(status))

    def _on_minutes_done(self, meeting_id: int) -> None:
        self._minutes_finished("")
        if meeting_id == self._meeting_id:
            self._show_minutes()

    def _on_line_clicked(self, item: QListWidgetItem) -> None:
        self.begin_edit(item.data(_ROLE_ID))

    # ---- editing ------------------------------------------------------------------
    def begin_edit(self, segment_id: int) -> None:
        seg = self._segments.get(segment_id)
        if seg is None:
            return
        self._editing_id = segment_id
        self.editor.setPlainText(store.effective_text(seg))
        self.edit_hint.setVisible(False)
        self.editor_box.setVisible(True)
        self.reset_button.setVisible(seg["edited_text"] is not None)
        self.editor.setFocus()

    def _close_editor(self) -> None:
        self._editing_id = None
        self.editor_box.setVisible(False)
        self.edit_hint.setVisible(True)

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
            self.changed.emit()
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
        saved = store.get_notes(self._meeting_id)
        mins = saved["minutes"] if saved else None
        text = export.to_markdown(meeting, segs, mins) if kind == "md" else export.to_html(meeting, segs, mins)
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
