"""
The sidebar folds away in a narrow window and comes back in a wide one; the
toggle button works at any width; the meeting bar fits a narrow window
(export/delete sit in one menu); the import percent is in the label.

Run: QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python3 dev/test_sidebar_fold.py
"""

import os
import sys
import tempfile

os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from saghi.meetings import store  # noqa: E402
from saghi.settings import SettingsManager  # noqa: E402
from saghi.ui.engine_status import EngineStatusBridge  # noqa: E402
from saghi.ui.mainwindow import MainWindow  # noqa: E402

failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


class _StubEngine:
    is_loaded = False
    device = None
    stack_path = None


eng = _StubEngine()
w = MainWindow(SettingsManager(), eng, EngineStatusBridge(eng))
check("window can be made small", w.minimumWidth() <= 460)
w.resize(900, 600)
w.show()
app.processEvents()
check("wide window: sidebar open", getattr(w, "sidebar_open", None) is True)

w.resize(560, 600)
app.processEvents()
check("narrow window: sidebar folds", getattr(w, "sidebar_open", None) is False)

if hasattr(w, "sidebar_toggle"):
    w.sidebar_toggle.click()
    app.processEvents()
    check("toggle opens it in a narrow window", w.sidebar_open is True)
    w.resize(900, 600)
    app.processEvents()
    check("wide again: open", w.sidebar_open is True)
    w.sidebar_toggle.click()
    app.processEvents()
    check("toggle closes it in a wide window", w.sidebar_open is False)
else:
    check("sidebar toggle exists", False)

mp = w.meetings_page
mp.open_meeting(store.create_meeting("اجتماع بعنوان طويل نسبيًا للتجربة", duration_s=60, status="done"))
w.navigate("meetings")
w.resize(w.minimumWidth(), 600)
app.processEvents()
bar = mp.bar
check("meeting actions are toolbar icons, no text menu button", not hasattr(mp, "more_button") and not mp.share_button.text() and not mp.delete_button.text())
check("the meeting toolbar fits the smallest window", all(
    b.isVisible() and bar.rect().contains(b.geometry()) for b in (mp.back_button, mp.minutes_button, mp.share_button, mp.delete_button)))
check("import bar shows no clipped text", not mp.import_bar.isTextVisible())
mp._dictating = lambda: False
mp._on_progress(71.4)
check("percent shown in the label", "71%" in mp.import_label.text())

print("\nFAILED: " + ", ".join(failures) if failures else "\nALL PASSED")
sys.exit(1 if failures else 0)
