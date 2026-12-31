#!/usr/bin/env python3
"""
Tests for "transcribe again" on the History page and the last dictations on
Home (fake engine, temp data dir: no model, no network).

Run:
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) <venv>/bin/python dev/test_history_retry.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp(prefix="saghi-retry-test-"))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

from saghi import history, paths, settings  # noqa: E402
from saghi.ui import history_page, home_page, strings  # noqa: E402
from saghi.ui.history_page import HistoryPage  # noqa: E402
from saghi.ui.home_page import HomePage  # noqa: E402

_checks = 0


def check(cond: bool, msg: str) -> None:
    global _checks
    assert cond, f"FAILED: {msg}"
    _checks += 1
    print(f"ok: {msg}")


def wait_until(cond, timeout: float = 5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    return False


class FakeEngine:
    def __init__(self) -> None:
        self.text = "the meeting is on Sunday"
        self.error = None
        self.gate = None  # a threading.Event the call waits on
        self.gate_timeout = 5.0
        self.calls = []

    def transcribe_array(self, audio, sr, language="ar", cleanup_level="light"):
        self.calls.append((len(audio), sr, language, cleanup_level))
        if self.gate is not None:
            self.gate.wait(self.gate_timeout)
        if self.error:
            raise self.error
        return SimpleNamespace(
            text=self.text, raw_text=self.text, language=language, duration_s=len(audio) / sr, inference_s=0.1
        )


def wav(name: str, seconds: float, sr: int = 16000):
    paths.ensure_dirs()
    path = paths.recordings_dir() / name
    sf.write(str(path), np.zeros(int(seconds * sr), dtype="float32"), sr)
    return path


def add(text="نص تجريبي", source="dictation", duration=2.0, audio=None, language="ar"):
    return history.add_entry(source=source, language=language, cleanup_level="light", duration_s=duration,
                             inference_s=0.2, raw_text=text, text=text, audio_filename=audio)


def created(entry) -> float:
    return datetime.fromisoformat(entry["created_at"]).timestamp()


def reset() -> None:
    history.clear_all()
    for f in paths.recordings_dir().glob("*"):
        f.unlink()


# ---- history.recording_for ------------------------------------------------------
paths.ensure_dirs()
linked = wav("20260101-100000-000.wav", 2.0)
e = add(audio=linked.name)
check(history.recording_for(e) == linked, "a linked file is found")
check(history.recording_for(add(source="retry", audio=linked.name)) == linked, "...for a retry row too")
for src in ("api", "filejob", "cli"):
    check(history.recording_for(add(source=src, audio=linked.name)) is None, f"a {src} row never has a recording")
check(history.recording_for(add(audio="gone.wav")) is None, "a missing linked file gives None")

outside = paths.data_dir() / "secret.wav"
sf.write(str(outside), np.zeros(16000, dtype="float32"), 16000)
check(history.recording_for(add(audio="../secret.wav")) is None, "path traversal does not leave recordings/")
check(history.recording_for(add(audio=str(outside))) is None, "an absolute path does not leave recordings/")
check(history.recording_for(add(audio="..")) is None, "'..' is not a recording")
check(history.recording_for(add(audio=f"../../{linked.name}")) == linked, "only the file name is used")

reset()
e = add(duration=3.0)
f = wav("a.wav", 3.0)
os.utime(f, (created(e) + 0.5, created(e) + 0.5))
check(history.recording_for(e) == f, "legacy row: matched by time and length")
for delta, label in ((-0.5, "written before the row"), (2.5, "written over 2 s after")):
    os.utime(f, (created(e) + delta, created(e) + delta))
    check(history.recording_for(e) is None, f"legacy row: a wav {label} does not match")
wav("a.wav", 3.2)
os.utime(f, (created(e) + 0.5, created(e) + 0.5))
check(history.recording_for(e) is None, "legacy row: length off by 0.2 s does not match")
wav("a.wav", 3.0)
os.utime(f, (created(e) + 0.5, created(e) + 0.5))
g = wav("b.wav", 3.0)
os.utime(g, (created(e) + 1.0, created(e) + 1.0))
check(history.recording_for(e) is None, "legacy row: two matches means none")
check(history.recording_for(dict(e, audio_filename="gone.wav")) is None,
      "a named but missing file does not fall back to matching")

# ---- recent / stats ------------------------------------------------------------------
reset()
check(history.recent() == [], "recent() of an empty history")
for i in range(4):
    add(f"إملاء {i}")
add("ملف", source="filejob")
before = history.stats()
add("same words again", source="retry")
check(history.stats() == before, "stats() skips retry rows")
check([r["text"] for r in history.recent()] == ["إملاء 3", "إملاء 2", "إملاء 1"], "recent(): newest 3 dictations only")
check(history.recent(1, source="retry")[0]["text"] == "same words again", "recent() takes a source")

# ---- History page: switch off is today's page ------------------------------------
reset()
sm = settings.SettingsManager()
sm.update(cleanup_level="medium")
rec = wav("one.wav", 2.0)
original = add("الاجتماع يوم الأحد", audio=rec.name)
other = add("نص ثاني بدون تسجيل")

page = HistoryPage()
check(page.retry_row.isHidden(), "the retry button is hidden by default")
with patch.object(history, "recording_for") as looked:
    page.refresh()
    page.results_list.setCurrentRow(1)
check(not looked.called, "with the switch off nothing looks for recordings")
check(page.retry_selected("en") is False, "...and nothing can start")

engine = FakeEngine()
page.set_retry_enabled(True)
check(not page.retry_row.isHidden() and not page.retry_btn.isEnabled(), "enabled without an engine: shown but disabled")
page.set_retry_context(engine, sm)
check(len(page.retry_menu.actions()) == 2, "the menu offers two languages")


def select(entry) -> None:
    page.results_list.setCurrentRow(page._row_of(entry["id"]))


def run(language="en") -> None:
    check(page.retry_selected(language), f"retry starts ({language})")
    check(wait_until(lambda: page._worker is None), "...and finishes")


select(other)
check(not page.retry_btn.isEnabled() and page.retry_status.text() == strings.HISTORY_RETRY_NO_RECORDING,
      "no recording: disabled with a hint")
select(original)
check(page.retry_btn.isEnabled() and page.retry_status.text() == "", "with a recording: enabled, no hint")

# other language: a new row, the original untouched, the selection moves to it
page.retry_menu.actions()[1].trigger()
check(page.retry_btn.text() == strings.HISTORY_RETRY_RUNNING and not page.retry_btn.isEnabled(),
      "busy text while running")
check(wait_until(lambda: page._worker is None), "the menu action runs a retry")
check(engine.calls[-1] == (32000, 16000, "en", "medium"), "the engine gets the wav, the language and the cleanup level")
new = history.latest()
check(history.count() == 3 and new["source"] == "retry" and new["language"] == "en", "the result is a new retry row")
check(new["audio_filename"] == rec.name and new["cleanup_level"] == "medium", "...with the same audio")
check(history.get_entry(original["id"]) == original, "the original is untouched")
check(page._selected_id == new["id"] and page.detail_view.toPlainText() == engine.text, "the new row is selected")
check(strings.HISTORY_RETRY_SOURCE_LABEL in page.meta_label.text() and "retry" not in page.meta_label.text(),
      "a retry row is labelled in Arabic")
check(page.retry_btn.text().startswith(strings.HISTORY_RETRY_BUTTON) and page.retry_btn.isEnabled(), "the button is back")

# same text, empty, engine raising
select(original)
engine.text = original["text"] + "  "
run("ar")
check(history.count() == 3 and page.retry_status.text() == strings.HISTORY_RETRY_SAME, "same text: no new row")
select(other)
select(original)
check(page.retry_status.text() == "", "the message goes away when the selection moves")
engine.text = "   "
run()
check(history.count() == 3 and page.retry_status.text() == strings.HISTORY_RETRY_EMPTY, "empty: no new row")
engine.error = RuntimeError("boom")
run()
check(history.count() == 3 and page.retry_status.text() == strings.HISTORY_RETRY_FAILED, "failure: a short message")
check(page.retry_status.objectName() == "errorText" and page.retry_btn.isEnabled(), "...in red, and it can be retried")
engine.error = None

# busy
calls = len(engine.calls)
page.set_busy_check(lambda: True)
check(page.retry_selected("en") is False and len(engine.calls) == calls, "refused while dictating")
check(page.retry_status.text() == strings.HISTORY_RETRY_BUSY, "...politely")
page.set_busy_check(lambda: False)

# selecting another row while it runs
engine.text, engine.gate = "another result", threading.Event()
select(original)
check(page.retry_selected("en"), "retry starts")
check(page.retry_selected("ar") is False, "one retry at a time")
select(other)
check(not page.retry_btn.isEnabled() and page.detail_view.toPlainText() == other["text"],
      "another row can be read while it runs")
engine.gate.set()
check(wait_until(lambda: page._worker is None), "it finishes")
check(history.count() == 4 and page._selected_id == other["id"], "the user's selection is kept")
check(page.detail_view.toPlainText() == other["text"], "...and so is the text on screen")

# a search that hides the new row keeps the original selected
engine.text, engine.gate = "hidden by the search", None
page.search_box.setText("الأحد")
select(original)
run()
check(history.count() == 5 and page._selected_id == original["id"], "new row hidden by a search: selection stays")
page.search_box.setText("")

# leaving the page while it runs
engine.text, engine.gate = "after leaving", threading.Event()
page.show()
select(original)
page.retry_selected("en")
page.hide()
engine.gate.set()
check(wait_until(lambda: page._worker is None) and history.count() == 6, "leaving the page is safe")

# deleting the entry while it runs: nothing comes back
engine.text, engine.gate = "must not appear", threading.Event()
doomed = add("سيحذف", audio=rec.name)
page.refresh()
select(doomed)
page.retry_selected("en")
page.delete_selected(confirm=False)
engine.gate.set()
check(wait_until(lambda: page._worker is None) and history.count() == 6, "a deleted entry gets no new row")

# a retry that finishes while the delete question is open
engine.text, engine.gate = "finished during the question", threading.Event()
select(original)
page.retry_selected("en")


def answer_late(*_a):
    engine.gate.set()
    assert wait_until(lambda: page._worker is None)
    return True


with patch("saghi.ui.widgets.confirm_destructive", side_effect=answer_late):
    page.delete_selected()
check(history.get_entry(original["id"]) is None and history.latest()["text"] == engine.text,
      "delete removes the entry that was asked about, not the new one")

# too long
engine.gate = None
long_wav = wav("long.wav", 301, sr=8000)
long_entry = add("تسجيل طويل", duration=301, audio=long_wav.name)
page.refresh()
select(long_entry)
calls = len(engine.calls)
check(not page.retry_btn.isEnabled() and page.retry_status.text() == strings.HISTORY_RETRY_TOO_LONG,
      "over 5 minutes: disabled with a hint")
check(page.retry_selected("en") is False and len(engine.calls) == calls, "...and never sent to the engine")

# empty history
history.clear_all()
page.refresh()
check(page._stack.currentIndex() == 1 and not page.retry_btn.isEnabled(), "empty history: empty state")

# shutdown mid-run (the fake returns in under the 300 ms grace period)
entry = add("قبل الإغلاق", audio=rec.name)
page.refresh()
engine.text, engine.gate, engine.gate_timeout = "too late", threading.Event(), 0.15
page.retry_selected("en")
worker = page._worker
page.shutdown()
check(worker.isFinished() and page._worker is None, "shutdown waits for the worker")
for _ in range(20):
    app.processEvents()
    time.sleep(0.005)
check(history.count() == 1, "...and its result is dropped")
page.shutdown()
check(True, "shutdown twice is fine")

page.set_retry_enabled(False)
check(page.retry_row.isHidden(), "switching off hides the button")

# ---- Home --------------------------------------------------------------------------
reset()
home = HomePage(sm)
check(home.recent_box.isHidden(), "the recent card is hidden by default")
add("قبل التفعيل")
home.refresh()
check(home.recent_box.isHidden() and not home.recent_rows, "...even with history")
history.clear_all()
home.set_recent_enabled(True)
check(home.recent_box.isHidden(), "enabled with an empty history: still hidden")
for text in ("أول", "ثاني", "Zoom غدًا الساعة 4\nسطر ثاني", "رابع"):
    add(text)
add("ملف", source="filejob")
add("إعادة", source="retry")
home.show()
app.processEvents()
check(not home.recent_box.isHidden() and len(home.recent_rows) == 3, "shown with the newest 3 dictations")
check([r.line.text().lstrip("\u200f") for r in home.recent_rows] == ["رابع", "Zoom غدًا الساعة 4", "ثاني"],
      "first line only, newest first")
check(home.recent_rows[1].line.text().startswith("\u200f"), "an English first word keeps right-to-left order")

row = home.recent_rows[1]
row.copy_btn.click()
check(QApplication.clipboard().text() == "Zoom غدًا الساعة 4\nسطر ثاني", "copy puts the whole text on the clipboard")
check(row.copied and row.copy_btn.toolTip() == strings.HOME_RECENT_COPIED, "...and shows the tick")
home.refresh()
check(home.recent_rows[1] is row and row.copied, "the tick survives the refresh timer")
check(wait_until(lambda: not row.copied, timeout=3), "the tick goes away by itself")
row.copy_btn.click()
add("خامس")
home.refresh()
check(home.recent_rows[1] is not row and home.recent_rows[0].line.text().endswith("خامس"), "a new dictation rebuilds")
app.processEvents()
check(wait_until(lambda: True), "the old rows are deleted without errors")
history.clear_all()
home.refresh()
check(home.recent_box.isHidden(), "history cleared: hidden again")
add("جديد")
home.refresh()
check(not home.recent_box.isHidden() and len(home.recent_rows) == 1, "one dictation, one row")
home.set_recent_enabled(False)
check(home.recent_box.isHidden(), "switching off hides the card")
home.close()

print(f"\nALL PASSED ({_checks} checks)")
