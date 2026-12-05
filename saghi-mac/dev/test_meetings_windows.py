"""
Meeting imports transcribe in long windows (about 12-28 s, cut at real pauses),
not the 0.5-20 s pause-split pieces of a file job: very short pieces lose the
sentence context and the model guesses words (measured on a real 6-minute
Saudi meeting: 73% word agreement with short pieces, 91.5% with long windows).

Run: QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python3 dev/test_meetings_windows.py
"""

import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp())

from saghi.engine import TranscribeResult  # noqa: E402
from saghi.meetings import importer, store  # noqa: E402

SR = 16000


class FakeEngine:
    is_loaded = True

    def __init__(self):
        self.lengths = []

    def transcribe_array(self, arr, sr, language="ar", cleanup_level="light"):
        self.lengths.append(len(arr) / sr)
        return TranscribeResult(text="كلام", raw_text="كلام", language=language,
                                duration_s=len(arr) / sr, inference_s=0.0)


# 40 s of "speech": 1.5 s noise bursts separated by 0.3 s pauses
rng = np.random.default_rng(0)
parts = []
for _ in range(22):
    parts.append(rng.normal(0, 0.3, int(1.5 * SR)).astype(np.float32))
    parts.append(np.zeros(int(0.3 * SR), dtype=np.float32))
audio = np.concatenate(parts)
src = Path(tempfile.mkdtemp()) / "talk.wav"
sf.write(str(src), audio, SR)

eng = FakeEngine()
mid = importer.import_recording(eng, src, title="t")
n = len(eng.lengths)
print(f"windows: {n}, lengths: {[round(x, 1) for x in eng.lengths]}")
ok = 1 <= n <= 4 and min(eng.lengths) >= 8.0
print("PASS long windows" if ok else "FAIL long windows")
segs = store.list_segments(mid)
ok2 = len(segs) == n and all(s["end_s"] > s["start_s"] for s in segs)
print("PASS one stored line per window" if ok2 else "FAIL one stored line per window")
leftover = list((Path(os.environ["SAGHI_DATA_DIR"]) / "file-jobs").glob("*"))
ok3 = not leftover
print("PASS no file-job left in the data dir" if ok3 else f"FAIL file-job left: {leftover}")
sys.exit(0 if ok and ok2 and ok3 else 1)
