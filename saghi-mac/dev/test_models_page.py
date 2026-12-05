#!/usr/bin/env python3
"""Models page: transcription list/switch, Ollama list, saved minutes model (offscreen).

A fake Ollama answers /api/tags on 127.0.0.1; fake .gguf files stand in for the bundled models.

Run (from saghi-mac/):
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python dev/test_models_page.py
"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp(prefix="saghi-models-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

from saghi import gguf_engine, llm, models, settings  # noqa: E402
from saghi.gguf_engine import GgufEngine  # noqa: E402
from saghi.meetings import notes  # noqa: E402
from saghi.ui.models_page import ModelsPage  # noqa: E402

app = QApplication.instance() or QApplication([])
_n = 0


def check(cond, msg):
    global _n
    assert cond, f"FAILED: {msg}"
    _n += 1
    print(f"ok: {msg}")


# ---- fake Ollama ----
TAGS = {"models": [
    {"name": "gemma4-e4b-arabic:q4km", "size": 5_000_000_000},
    {"name": "gemma4:e2b", "size": 7_000_000_000},
    {"name": "karnak-6b:q4km", "size": 4_000_000_000},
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
fake_url = f"http://127.0.0.1:{srv.server_port}"
dead_url = "http://127.0.0.1:9"  # nothing listens here
real_url = llm.OLLAMA_URL

# ---- fake model files ----
res = Path(tempfile.mkdtemp())
(res / "model-gguf").mkdir()
q6 = res / "model-gguf" / "cohere-transcribe-arabic-Q6_K.gguf"
q8 = res / "model-gguf" / "cohere-transcribe-arabic-Q8_0.gguf"
extra = res / "model-gguf" / "other-model.gguf"
for f in (q6, q8, extra):
    f.write_bytes(b"x" * 2048)
gguf_engine._APP_RES = res
os.environ.pop("SAGHI_GGUF_MODEL", None)
os.environ["SAGHI_MODEL_DIR"] = str(res / "no-pytorch")

# 1. llm.list_models
llm.OLLAMA_URL = fake_url
got = llm.list_models()
check([m["name"] for m in got] == [m["name"] for m in TAGS["models"]] and got[0]["size"] == 5_000_000_000, "list_models returns name + size")
llm.OLLAMA_URL = dead_url
check(llm.list_models(timeout=0.5) is None, "list_models: Ollama down -> None, no raise")
check(llm.list_models("http://192.168.1.5:11434") is None, "non-loopback host is refused (None)")

# 2. settings default + coercion
check(settings.Settings().minutes_model == "", "minutes_model defaults to empty")
check(settings._coerce({"minutes_model": 5}).minutes_model == "", "bad minutes_model -> empty")

# 3. notes.default_backend
llm.OLLAMA_URL = fake_url
check(notes.default_backend().model == "gemma4-e4b-arabic:q4km", "unset -> automatic pick (unchanged behaviour)")
settings.save(settings.Settings(minutes_model="karnak-6b:q4km"))
check(notes.default_backend().model == "karnak-6b:q4km", "saved choice is used")
settings.save(settings.Settings(minutes_model="gone:latest"))
check(notes.default_backend().model == "gemma4-e4b-arabic:q4km", "saved model missing -> falls back to detect()")
llm.OLLAMA_URL = dead_url
settings.save(settings.Settings(minutes_model="karnak-6b:q4km"))
try:
    notes.default_backend()
    check(False, "Ollama down must raise MinutesUnavailable")
except notes.MinutesUnavailable:
    check(True, "Ollama down -> MinutesUnavailable (hint, no crash)")
settings.save(settings.Settings())

# 4. transcription list / active / switch
items = models.transcription_models()
check([Path(m["id"]).name for m in items] == sorted(Path(m["id"]).name for m in items) and len(items) == 3, "three model files listed")
sm = settings.SettingsManager()
check(models.active_transcription_id(sm.current) == str(q6), "default setting -> Q6_K active (unchanged)")

eng = GgufEngine(model_path=q6)
eng._ready = True  # pretend a model is loaded
with eng._lock:  # a take is running in this thread...
    live = models.apply_transcription(sm, str(q8), eng)
check(live and sm.current.gguf_variant == "full" and sm.current.gguf_model == "", "switch to Q8_0 writes variant full")
check(eng._ready is False and eng._model_arg == str(q8), "engine will reload with the new file on the next take")
check(models.active_transcription_id(sm.current) == str(q8), "Q8_0 now active")
models.apply_transcription(sm, str(extra), eng)
check(sm.current.gguf_model == str(extra) and models.active_transcription_id(sm.current) == str(extra), "other .gguf stored as explicit path")
check(models.apply_transcription(sm, str(q6), None) is False and sm.current.gguf_variant == "fast", "no live engine -> restart note, setting saved")

# 5. the page
llm.OLLAMA_URL = fake_url
sm.update(minutes_model="")
page = ModelsPage(sm, eng)
page.show()
page.refresh()
page.wait_for_fetch()
check(len(page.asr_radios) == 3 and page.asr_radios[str(q6)].isChecked(), "page lists models, active one checked")
check(set(page.min_radios) == {m["name"] for m in TAGS["models"]}, "page lists the Ollama models, no automatic row")
_rec = models.minutes_models()[1]
check(page.min_radios[_rec].isChecked() and sm.current.minutes_model == "", "recommended one selected when nothing saved, nothing written")
page.min_radios["karnak-6b:q4km"].setChecked(True)
check(sm.current.minutes_model == "karnak-6b:q4km" and settings.load().minutes_model == "karnak-6b:q4km", "picking a minutes model saves it")
page.asr_radios[str(q8)].setChecked(True)
check(sm.current.gguf_variant == "full" and eng._model_arg == str(q8) and not page.asr_note.isVisible(), "picking Q8_0 on the page: live, no restart note")
page.asr_radios[str(q6)].setChecked(True)

# no live engine (PyTorch on a developer machine): the note and the restart button
page2 = ModelsPage(sm, None)
page2.show()
restarts = []
page2.restart_requested.connect(lambda: restarts.append(1))
check(page2.asr_note.isHidden(), "no restart note before a change")
page2.asr_radios[str(q8)].setChecked(True)
check(not page2.asr_note.isHidden(), "a switch that cannot apply live shows the restart note")
page2.restart_btn.click()
check(restarts == [1], "the restart button emits restart_requested")
page2.asr_radios[str(q6)].setChecked(True)
page2.wait_for_fetch()
page2.close()

llm.OLLAMA_URL = dead_url
page.refresh()
page.wait_for_fetch()
check("Ollama" in page.minutes_status.text() and not page.min_radios, "Ollama down -> plain hint, no list")
page.close()

print(f"\nALL {_n} CHECKS PASSED")
