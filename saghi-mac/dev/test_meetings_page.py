#!/usr/bin/env python3
"""Meetings page GUI smoke (offscreen, fake engine, no model).

Run (from saghi-mac/):
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python dev/test_meetings_page.py
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp(prefix="saghi-meet-page-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

from saghi.meetings import store  # noqa: E402
from saghi.ui import strings  # noqa: E402
from saghi.ui.meetings_page import _ROLE_ID, MeetingsPage  # noqa: E402

app = QApplication.instance() or QApplication([])
_n = 0


def check(cond, msg):
    global _n
    assert cond, f"FAILED: {msg}"
    _n += 1
    print(f"ok: {msg}")


mid = store.create_meeting("اجتماع تجريبي", duration_s=20, status="done")
ids = store.add_segments(mid, [
    {"start_s": 0, "end_s": 4, "raw_text": "مرحبا بكم", "text": "مرحبا بكم"},
    {"start_s": 5, "end_s": 9, "raw_text": "الميزانية ٥٠", "text": "الميزانية ٥٠", "flags": ["number"]},
])

page = MeetingsPage(engine=None)
page.show()
page.refresh()
check(page.list.count() == 2 and not page.empty_label.isVisible(), "meeting listed under a day heading")
check(page.list.item(0).text() == strings.MEETINGS_DAY_TODAY and page.list.item(0).data(_ROLE_ID) is None, "heading reads «اليوم»")
page._on_list_clicked(page.list.item(0))
check(page.stack.currentIndex() == 0, "clicking a heading opens nothing")
page._on_list_clicked(page.list.item(1))
check(page.stack.currentIndex() == 1 and page.tabs.currentIndex() == 1, "a meeting with no minutes opens on the transcript tab")
check(page.minutes_empty.isVisibleTo(page) is False, "the empty-minutes hint lives on the summary tab")
page.tabs.setCurrentIndex(0)
check(page.minutes_empty.isVisibleTo(page), "summary tab shows the no-minutes hint")
page.show_list()

page.set_busy_check(lambda: True)
check(page.start_import("/nonexistent.wav") is False and page.error_label.isVisible(), "import refused while dictating")
page.set_busy_check(lambda: False)

page.search_box.setText("الميزانيه")
check(page.list.count() == 1, "search shows the hit")
page._on_list_clicked(page.list.item(0))
check(page.stack.currentIndex() == 1 and page.lines.currentRow() == 1, "hit opens meeting at the line")
check(strings.MEETINGS_FLAG_MARK in page.lines.item(1).text() and strings.MEETINGS_FLAG_MARK not in page.lines.item(0).text(), "flag mark on flagged line only")

page.begin_edit(ids[0])
page.editor.setPlainText("أهلا بكم جميعا")
page.save_edit()
check(store.get_segment(ids[0])["edited_text"] == "أهلا بكم جميعا" and "أهلا" in page.lines.item(0).text(), "edit saved and shown")
check(store.get_segment(ids[0])["raw_text"] == "مرحبا بكم", "raw text untouched")

tmp = Path(tempfile.mkdtemp())
page.export_to("md", str(tmp / "m.md"))
page.export_to("html", str(tmp / "m.html"))
md = (tmp / "m.md").read_text(encoding="utf-8")
ht = (tmp / "m.html").read_text(encoding="utf-8")
check("# اجتماع تجريبي" in md and "[00:00]" in md and "أهلا بكم جميعا" in md, "markdown export")
check('dir="rtl"' in ht and "أهلا بكم جميعا" in ht, "RTL html export")

page.delete_current()
check(store.get_meeting(mid) is None and page.stack.currentIndex() == 0, "delete returns to list")
print(f"{_n} checks passed")
