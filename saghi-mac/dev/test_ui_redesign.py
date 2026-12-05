#!/usr/bin/env python3
"""The five owner complaints behind the UI redesign (docs/UI_DESIGN.md), one block each.

  1. File transcription is a main page in the sidebar, not a button in Settings.
  2. A meeting's actions are plain icon toolbar buttons (no boxed «المزيد»).
  3. Dictionary: one obvious action per suggestion, a quiet dismiss, plain wording.
  4. The sidebar toggle sits in the window toolbar, on the title's row.
  5. Models: no «تلقائي» row; the recommended model is preselected and marked once.

Run (from saghi-mac/):
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python dev/test_ui_redesign.py
"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp(prefix="saghi-ui-redesign-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton,
    QApplication,
    QDialog,
    QLabel,
    QPushButton,
    QToolButton,
    QWidget,
)

app = QApplication.instance() or QApplication(sys.argv)
app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

from saghi import llm, vocab_store  # noqa: E402
from saghi.meetings import store  # noqa: E402
from saghi.settings import SettingsManager  # noqa: E402
from saghi.ui.engine_status import EngineStatusBridge  # noqa: E402
from saghi.ui.mainwindow import MainWindow  # noqa: E402

failures = []
_n = 0


def check(name, cond):
    global _n
    _n += 1
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


def texts(widget):
    """Every text a user can read on `widget` (labels and buttons)."""
    out = [w.text() for w in widget.findChildren(QLabel)]
    out += [w.text() for w in widget.findChildren(QAbstractButton)]
    return [t for t in out if t]


def inside(child, ancestor) -> bool:
    w = child
    while w is not None:
        if w is ancestor:
            return True
        w = w.parentWidget()
    return False


# ---- a fake Ollama so the Models page has a list -------------------------------
TAGS = {"models": [
    {"name": "karnak-6b:q4km", "size": 4_000_000_000},
    {"name": "gemma4-e4b-arabic:q4km", "size": 5_000_000_000},
    {"name": "gemma4:e2b", "size": 7_000_000_000},
]}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        body = json.dumps(TAGS).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
llm.OLLAMA_URL = f"http://127.0.0.1:{srv.server_port}"

# ---- data: one meeting, one suggestion, two approved words ----------------------
mid = store.create_meeting("اجتماع تجريبي بعنوان طويل قليلًا للتأكد من القص", duration_s=20, status="done")
store.add_segments(mid, [{"start_s": 0, "end_s": 4, "raw_text": "مرحبا بكم", "text": "مرحبا بكم"}])
vocab_store.learn("زرنا شركة لوما تك أمس", "زرنا شركة لومي تك أمس")
vocab_store.add_manual("سديم")
vocab_store.add_manual("اوتلوك => Outlook")


class _StubEngine:
    is_loaded = False
    device = None
    stack_path = None


eng = _StubEngine()
sm = SettingsManager()
w = MainWindow(sm, eng, EngineStatusBridge(eng))
w.resize(900, 640)
w.show()
app.processEvents()

# ---- 1. file transcription is a main page -----------------------------------------
print("\n1. file transcription")
row = w.nav.rows.get("filejob")
check("the sidebar has a «تفريغ ملف» entry", row is not None)
check("...at the top level, with an icon", row is not None and not row.sub and bool(row.icon_name))
try:
    w.navigate("filejob")
    app.processEvents()
    shown = w.filejob_page.isVisible() and inside(w.filejob_page, w.pages)
except Exception:  # noqa: BLE001 -- the old window has no such page
    shown = False
check("navigating to it shows the page inside the window", shown)
check("no separate dialog holds it", not any(inside(w.filejob_page, d) for d in w.findChildren(QDialog)))
check("Settings has no file-transcription button", not hasattr(w.settings_page, "filejob_btn"))

# ---- 2. meeting actions are icon toolbar buttons -----------------------------------
print("\n2. meeting toolbar")
mp = w.meetings_page
w.navigate("meetings")
mp.open_meeting(mid)
app.processEvents()
check("no «المزيد» button", "المزيد" not in texts(w))
for attr, what in (("share_button", "export"), ("delete_button", "delete")):
    b = getattr(mp, attr, None)
    ok = isinstance(b, QToolButton)
    check(f"{what}: a tool button", ok)
    check(f"{what}: icon only, with a tooltip and an accessible name",
          ok and not b.icon().isNull() and b.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
          and bool(b.toolTip()) and bool(b.accessibleName()))
    check(f"{what}: visible while a meeting is open", ok and b.isVisible())
share = getattr(mp, "share_button", None)
check("export opens a menu with Markdown and HTML",
      share is not None and share.menu() is not None and len(share.menu().actions()) >= 2)
w.resize(w.minimumWidth(), 600)
app.processEvents()
fits = True
for attr in ("share_button", "delete_button", "minutes_button"):
    b = getattr(mp, attr, None)
    if b is None or not b.isVisible():
        fits = False
        continue
    left = b.mapTo(w, QPoint(0, 0)).x()
    fits = fits and left >= 0 and left + b.width() <= w.width()
check("the meeting's actions fit the smallest window", fits)
w.resize(900, 640)
app.processEvents()
if hasattr(mp, "show_list"):
    mp.show_list()

# ---- 3. dictionary: one obvious action per suggestion ---------------------------------
print("\n3. dictionary")
vp = w.vocabulary_page
vp.refresh()
app.processEvents()
rows = vp.findChildren(QWidget, "suggestionRow") or [
    r for r in vp.findChildren(QWidget, "vocabRow") if r.findChildren(QPushButton, "approve")
]
check("the suggestion is listed", len(rows) == 1)
r0 = rows[0] if rows else QWidget()
check("one push button per suggestion: approve", [b.objectName() for b in r0.findChildren(QPushButton)] == ["approve"])
dismiss = [b for b in r0.findChildren(QToolButton) if b.property("action") == "dismiss"]
check("a quiet dismiss icon beside it", len(dismiss) == 1 and bool(dismiss[0].toolTip()) and not dismiss[0].text())
sug_id = vocab_store.suggestions()[0]["id"]
if dismiss:
    dismiss[0].click()
    app.processEvents()
check("dismiss archives the suggestion (it is not suggested again)",
      sug_id in [x["id"] for x in vocab_store.rules("archived")])
check("a word typed by hand shows once, not as «س ← س»", not any("سديم" in t and "←" in t for t in texts(vp)))
check("the page says what the dictionary does", hasattr(vp, "intro") and len(vp.intro.text()) > 20)
check("adding a word does not need the «=>» syntax",
      hasattr(vp, "heard_edit") and "=>" not in vp.add_edit.placeholderText())
if hasattr(vp, "heard_edit"):
    vp.add_edit.setText("نجد")
    vp.heard_edit.setText("نجت")
    vp.add_btn.click()
    app.processEvents()
check("...a wrong/right pair typed in two fields is saved",
      any(x["heard"] == "نجت" and x["correct"] == "نجد" for x in vocab_store.rules("approved")))

# ---- 4. sidebar toggle in the window toolbar ---------------------------------------------
print("\n4. sidebar toggle")
w.navigate("home")
app.processEvents()
tg = w.sidebar_toggle
bar = getattr(w, "toolbar", None)
check("the toggle lives in a window-level toolbar strip",
      bar is not None and inside(tg, bar) and not inside(bar, w.pages) and not inside(bar, w.sidebar))
title = getattr(w, "title_label", None)
same_row = False
if title is not None and title.isVisible():
    ty = title.mapTo(w, title.rect().center()).y()
    same_row = abs(tg.mapTo(w, tg.rect().center()).y() - ty) <= 6
check("...on the same row as the page title", same_row)
check("...icon only, flat, with a tooltip",
      not tg.text() and tg.autoRaise() and bool(tg.toolTip()) and tg.objectName() == "toolbarButton")
gap = (w.width() - w.sidebar.width()) - (tg.mapTo(w, QPoint(0, 0)).x() + tg.width())
check("...next to the sidebar's edge", 0 <= gap <= 24)
tg.click()
app.processEvents()
check("it folds the sidebar and stays visible", w.sidebar_open is False and tg.isVisible())
tg.click()
app.processEvents()
check("...and brings it back", w.sidebar_open is True)

# ---- 5. models: no «تلقائي» row -------------------------------------------------------------
print("\n5. models")
w.navigate("settings.models")
mpg = w.models_page
mpg.refresh()
mpg.wait_for_fetch()
app.processEvents()
rec = "gemma4-e4b-arabic:q4km"
all_text = " | ".join(texts(mpg))
check("the list loaded", rec in all_text)
check("no «تلقائي» row", "تلقائي" not in all_text and "" not in mpg.min_radios)
check("«موصى به» appears exactly once", all_text.count("موصى به") == 1)
check("no «المستخدم الآن» tag: the checked row says it", "المستخدم الآن" not in all_text)
check("the recommended model is preselected", rec in mpg.min_radios and mpg.min_radios[rec].isChecked())
check("...without saving a choice", sm.current.minutes_model == "")
if "gemma4:e2b" in mpg.min_radios:
    mpg.min_radios["gemma4:e2b"].click()
    app.processEvents()
check("picking another model saves it", sm.current.minutes_model == "gemma4:e2b")
mpg.wait_for_fetch()
if rec in mpg.min_radios:
    mpg.min_radios[rec].click()
    app.processEvents()
check("picking the recommended one saves it by name", sm.current.minutes_model == rec)

# ---- 6. reading side and colour ----------------------------------------------------
from PySide6.QtGui import QPalette  # noqa: E402

from saghi.ui import strings as _strings, theme as _theme, widgets as _widgets  # noqa: E402

latin = _widgets.label("gemma4:e2b")
al = latin.alignment()
check("a Latin-only label still sits on the reading (right) side",
      bool(al & Qt.AlignmentFlag.AlignRight) and bool(al & Qt.AlignmentFlag.AlignAbsolute))
check("the Ollama hint starts with an Arabic word (else Qt lays the line out left-to-right)",
      "\u0600" <= _strings.MODELS_OLLAMA_DOWN[0] <= "\u06ff")
if sys.platform == "darwin" and hasattr(QPalette.ColorRole, "Accent"):
    check("selection uses the system accent colour, not the pale text-highlight tint",
          _theme.accent_color() == app.palette().color(QPalette.ColorRole.Accent).name())

print(f"\n{_n - len(failures)} of {_n} checks passed")
print("FAILED: " + ", ".join(failures) if failures else "ALL PASSED")
sys.exit(1 if failures else 0)
