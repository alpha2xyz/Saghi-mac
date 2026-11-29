#!/usr/bin/env python3
"""
An empty transcription (silence, or only a model hallucination such as
«(تحذير حرق)» that cleanup removed) must not paste anything: no clipboard
write, no Cmd+V, no blank history row. A normal result still pastes once.
Fakes only (no microphone, model, keyboard, sound or clipboard).

Run from saghi-mac/:
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) \
        SAGHI_NO_PERMISSION_PROMPT=1 <venv>/bin/python dev/test_empty_result.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

assert os.environ.get("SAGHI_DATA_DIR"), "Run with SAGHI_DATA_DIR set to a scratch directory (never the real data dir)"

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from saghi import paths  # noqa: E402
from saghi.cleanup import clean_transcript  # noqa: E402
from saghi.engine import TranscribeResult  # noqa: E402
from saghi.settings import SettingsManager  # noqa: E402
from saghi.ui import dictation as dictation_module  # noqa: E402
from saghi.ui.dictation import DictationController  # noqa: E402
from saghi.ui.engine_status import EngineStatusBridge  # noqa: E402

_checks = 0


def check(condition: bool, message: str) -> None:
    global _checks
    assert condition, f"FAILED: {message}"
    _checks += 1
    print(f"ok: {message}")


class _FakeRecorder:
    def start(self, device=None) -> None: ...

    def stop(self) -> np.ndarray:
        return np.full(16000, 0.01, dtype=np.float32)  # 1 s, not silent

    def cancel(self) -> None: ...

    def level(self):
        return np.zeros(0, dtype=np.float32), 0.0


class _FakeEngine:
    """Returns `raw` run through the real cleanup, like the real engines."""

    def __init__(self) -> None:
        self.is_loaded = True
        self.device = "cpu"
        self.stack_path = ""
        self.raw = ""

    def transcribe_array(self, audio, sr, language="ar", cleanup_level="light"):
        return TranscribeResult(raw_text=self.raw, text=clean_transcript(self.raw, cleanup_level),
                                language=language, duration_s=1.0, inference_s=0.0)


class _FakeHotkey:
    combo = "ctrl+cmd"

    def set_combo(self, combo): ...
    def start(self): ...
    def stop(self): ...


app = QApplication.instance() or QApplication(sys.argv)
paths.ensure_dirs()

pasted: list = []
saved: list = []
dictation_module.sounds.play = lambda name: None
dictation_module.paste.paste_text = lambda text, autopaste=False: (pasted.append(text), type("R", (), {"pasted": False})())[1]
dictation_module.history.add_entry = lambda **kw: saved.append(kw)

engine = _FakeEngine()
settings_manager = SettingsManager()
settings_manager.update(tap_to_toggle=True, sound_feedback=False, autopaste=False, save_recordings=False,
                        openrouter_enabled=False, cleanup_level="light")
controller = DictationController(engine, EngineStatusBridge(engine, poll_ms=3_600_000), settings_manager)
controller._hotkey = _FakeHotkey()
controller.recorder = _FakeRecorder()


def dictate(raw: str) -> None:
    pasted.clear()
    saved.clear()
    engine.raw = raw
    controller._on_hold_started()
    controller._press_time = time.monotonic() - 1.0  # held 1 s, stops on release
    controller._on_hold_ended()
    deadline = time.time() + 5
    while controller._busy and time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)
    check(not controller._busy, f"controller back to idle after {raw!r}")


for raw in ["(تحذير حرق)", "@@@فراغ", "", "   "]:
    dictate(raw)
    check(pasted == [], f"nothing pasted for {raw!r}")
    check(saved == [], f"no history row for {raw!r}")

dictate("السلام عليكم")
check(pasted == ["السلام عليكم. "], f"a real take still pastes once (got {pasted})")
check(len(saved) == 1, "a real take is saved to history")

print(f"\nALL PASSED ({_checks} checks)")
