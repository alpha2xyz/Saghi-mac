#!/usr/bin/env python3
"""
Screenshots of every Saghi page for review: RTL, light and dark, a wide and a
narrow window. The pages come from saghi/ui/pages.py, so a new page is
photographed without touching this file.

Run from saghi-mac/:
    PYTHONPATH=. <venv>/bin/python dev/grab_screens.py OUT_DIR [name ...]

By default Qt draws offscreen with its Fusion style (works on Linux too).
With SHOTS_NATIVE=1 on a Mac the real macOS control style is used; the window
is never put on screen and the process shows no Dock icon.

All data is made up (this repo is public): no real names, paths or recordings.
It runs in a temporary data folder, a throwaway Keychain service and against a
fake local Ollama, so it never touches the installed app's data. OUT_DIR is
yours to choose; do not commit screenshots that show anything personal.
"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

NATIVE = bool(os.environ.get("SHOTS_NATIVE"))  # real macOS control style, window never put on screen
if NATIVE:
    os.environ.pop("QT_QPA_PLATFORM", None)
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SAGHI_DATA_DIR"] = tempfile.mkdtemp(prefix="saghi-shots-")
os.environ["SAGHI_KEYCHAIN_SERVICE"] = "Saghi-screenshots"
sys.path.insert(0, os.getcwd())

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from saghi import gguf_engine, history, llm, vocab_store  # noqa: E402
from saghi.meetings import export, store  # noqa: E402
from saghi.settings import SettingsManager  # noqa: E402
from saghi.ui.engine_status import EngineStatusBridge  # noqa: E402

if len(sys.argv) < 2:
    sys.exit(__doc__)
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
ONLY = set(sys.argv[2:])

TAGS = {"models": [
    {"name": "karnak-6b:q4km", "size": 3_650_000_000},
    {"name": "gemma4-e4b-arabic:q4km", "size": 5_370_000_000},
    {"name": "gemma4:e2b", "size": 7_500_000_000},
    {"name": "gemma4:26b", "size": 18_700_000_000},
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

res = Path(tempfile.mkdtemp())
(res / "model-gguf").mkdir()
for n in ("cohere-transcribe-arabic-Q6_K.gguf", "cohere-transcribe-arabic-Q8_0.gguf"):
    (res / "model-gguf" / n).write_bytes(b"x" * 4096)
gguf_engine._APP_RES = res
os.environ.pop("SAGHI_GGUF_MODEL", None)
os.environ["SAGHI_MODEL_DIR"] = str(res / "no-pytorch")

for e in (
    dict(source="dictation", language="ar", cleanup_level="light", duration_s=12.4, inference_s=3.1,
         raw_text="نحتاج نراجع خطة الأسبوع القادم ونرتب الأولويات قبل يوم الأحد",
         text="نحتاج نراجع خطة الأسبوع القادم ونرتب الأولويات قبل يوم الأحد.", audio_filename="a.wav"),
    dict(source="filejob", language="ar", cleanup_level="light", duration_s=340.0, inference_s=88.2,
         raw_text="هذا تسجيل طويل يتحدث عن خطة التسويق للعام القادم وتوزيع المهام على الفريق",
         text="هذا تسجيل طويل يتحدث عن خطة التسويق للعام القادم وتوزيع المهام على الفريق.", audio_filename="b.m4a"),
    dict(source="dictation", language="ar", cleanup_level="medium", duration_s=5.6, inference_s=1.9,
         raw_text="جدولة اجتماع مع فريق Zoom يوم الأحد الساعة 10 صباحًا",
         text="جدولة اجتماع مع فريق Zoom يوم الأحد الساعة 10 صباحًا", audio_filename="c.wav"),
):
    history.add_entry(**e)

mid = store.create_meeting("اجتماع خطة الربع القادم", duration_s=1260, status="done")
seg_ids = store.add_segments(mid, [
    {"start_s": 0, "end_s": 14, "raw_text": "t", "text": "نبدأ بمراجعة ما أنجزناه في الشهر الماضي ثم ننتقل إلى خطة الربع القادم."},
    {"start_s": 15, "end_s": 31, "raw_text": "t", "text": "الميزانية المقترحة للحملة خمسون ألفًا ونحتاج موافقة قبل نهاية الأسبوع.", "flags": ["number"]},
    {"start_s": 32, "end_s": 47, "raw_text": "t", "text": "نتفق أن يكون الإطلاق في بداية الشهر، والفريق التقني يجهز الصفحة."},
    {"start_s": 48, "end_s": 66, "raw_text": "t", "text": "من يتولى التواصل مع المورد؟ نحتاج عرض سعر مكتوب قبل الاجتماع القادم."},
    {"start_s": 67, "end_s": 80, "raw_text": "t", "text": "تمام، نرسل ملخص الاجتماع للجميع اليوم."},
])
keys = [k for k, _ in export.SECTION_TITLES]
mins = {k: [] for k in keys}
samples = [
    {"text": "مراجعة إنجازات الشهر الماضي ثم خطة الربع القادم", "evidence": [seg_ids[0]]},
    {"text": "ميزانية الحملة تحتاج موافقة قبل نهاية الأسبوع", "evidence": [seg_ids[1]]},
]
mins[keys[0]] = samples
if len(keys) > 1:
    mins[keys[1]] = [{"text": "الإطلاق في بداية الشهر", "evidence": [seg_ids[2]]}]
if len(keys) > 2:
    mins[keys[2]] = [{"text": "طلب عرض سعر مكتوب من المورد", "evidence": [seg_ids[3]], "owner": None, "due": None}]
store.save_notes(mid, "gemma4-e4b-arabic:q4km", mins)
mid2 = store.create_meeting("مكالمة متابعة المشروع", duration_s=540, status="done")
store.add_segments(mid2, [{"start_s": 0, "end_s": 9, "raw_text": "t", "text": "نراجع حالة المهام المفتوحة."}])

vocab_store.learn("أرسلنا العرض إلى شركة لوما تك أمس", "أرسلنا العرض إلى شركة لومي تك أمس")
vocab_store.learn("راجعنا التقرير مع سعاد", "راجعنا التقرير مع سعد")
vocab_store.add_manual("سديم")
vocab_store.add_manual("اوتلوك => Outlook")

app = QApplication.instance() or QApplication(sys.argv)
app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
if NATIVE:
    try:  # no Dock icon for this helper process
        import AppKit

        AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyProhibited)
    except Exception:  # noqa: BLE001
        pass
else:
    app.setStyle("Fusion")

from saghi.ui.mainwindow import MainWindow  # noqa: E402


def scheme(dark: bool) -> None:
    if NATIVE:
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light)
        for _ in range(5):
            app.processEvents()
        return
    if not dark:
        app.setPalette(app.style().standardPalette())
    else:
        pal = QPalette()
        for role, color in {
            QPalette.ColorRole.Window: "#1E1E20", QPalette.ColorRole.WindowText: "#F5F5F7",
            QPalette.ColorRole.Base: "#2B2B2E", QPalette.ColorRole.AlternateBase: "#323236",
            QPalette.ColorRole.Text: "#F5F5F7", QPalette.ColorRole.Button: "#3A3A3D",
            QPalette.ColorRole.ButtonText: "#F5F5F7", QPalette.ColorRole.Highlight: "#0A84FF",
            QPalette.ColorRole.HighlightedText: "#FFFFFF", QPalette.ColorRole.PlaceholderText: "#8E8E93",
        }.items():
            pal.setColor(role, QColor(color))
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
            pal.setColor(QPalette.ColorGroup.Disabled, role, QColor("#6E6E73"))
        app.setPalette(pal)
    app.processEvents()


class _StubEngine:
    is_loaded = False
    device = None
    stack_path = None


eng = _StubEngine()
w = MainWindow(SettingsManager(), eng, EngineStatusBridge(eng))
if NATIVE:
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
w.show()


def settle() -> None:
    for _ in range(4):
        app.processEvents()
    if hasattr(w, "home_page"):
        w.home_page.finish_animations()
    for a in w.findChildren(type(w._sidebar_anim)):
        if a.state() == a.State.Running:
            a.setCurrentTime(a.duration())
    for _ in range(3):
        app.processEvents()


def grab(name: str) -> None:
    settle()
    for page in w.pages.findChildren(type(w.pages)) + [w.pages]:
        cur = page.currentWidget()
        if cur is not None and cur.graphicsEffect() is not None:
            cur.setGraphicsEffect(None)
    settle()
    w.grab().save(str(OUT / f"{name}.png"))
    print("wrote", name)


def pages():
    """(name, callable that puts the window on that screen)."""
    out = []
    from saghi.ui import pages as registry

    nav_keys = [p.key for p in registry.PAGES]
    for k in nav_keys:
        out.append((k.replace(".", "-"), lambda k=k: w.navigate(k)))

    def meeting(tab):
        def go():
            mk = "meetings"
            w.navigate(mk)
            w.meetings_page.open_meeting(mid)
            w.meetings_page.tabs.setCurrentIndex(tab)
        return go

    out.append(("meeting-summary", meeting(0)))
    out.append(("meeting-transcript", meeting(1)))

    def editing():
        meeting(1)()
        w.meetings_page.begin_edit(seg_ids[1])
    out.append(("meeting-edit", editing))

    def back():
        w.meetings_page.show_list()
    out.append(("_back", back))
    return out


for dark in (False, True):
    scheme(dark)
    for size, tag in (((980, 680), "wide"), ((520, 600), "narrow")):
        w.resize(*size)
        settle()
        for name, go in pages():
            if ONLY and name not in ONLY and not name.startswith("_"):
                continue
            go()
            if hasattr(w, "models_page"):
                w.models_page.wait_for_fetch()
            if not name.startswith("_"):
                grab(f"{name}-{tag}-{'dark' if dark else 'light'}")
print("done", OUT)
