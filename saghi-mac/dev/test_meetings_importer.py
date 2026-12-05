#!/usr/bin/env python3
"""Meetings importer with a fake engine: wav import, ALAC m4a (macOS only), flags, dictation-wins. No model.

Run (from saghi-mac/):
    PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python dev/test_meetings_importer.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp(prefix="saghi-meet-imp-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from saghi import vocabulary  # noqa: E402
from saghi.meetings import importer, store  # noqa: E402

_n = 0


def check(cond, msg):
    global _n
    assert cond, f"FAILED: {msg}"
    _n += 1
    print(f"ok: {msg}")


@dataclass
class R:
    text: str
    raw_text: str


LINES = ["ناقشنا المنصه الجديده", "الميزانية ٥٠ ألف ريال", "this is english only", "نعم نعم نعم نعم نعم"]


class FakeEngine:
    def __init__(self):
        self.calls = 0
        self.log = []

    def transcribe_array(self, audio, sr, language="ar", cleanup_level="light"):
        t = LINES[self.calls % len(LINES)]
        self.calls += 1
        self.log.append(time.time())
        return R(t, t + " ")


def make_wav(path: Path, bursts=4, sr=16000):
    rng = np.random.default_rng(1)
    parts = []
    for _ in range(bursts):
        parts.append((rng.standard_normal(sr * 13) * 0.3).astype(np.float32))  # >= the 12 s import window
        parts.append(np.zeros(int(sr * 1.5), dtype=np.float32))
    sf.write(str(path), np.concatenate(parts), sr, subtype="PCM_16")


work = Path(tempfile.mkdtemp(prefix="saghi-meet-imp-files-"))
wav = work / "اجتماع.wav"
make_wav(wav)
vocab = vocabulary.Vocabulary.parse("منصة")

# flags (pure)
check("repetition" in importer.compute_flags("نعم نعم نعم نعم نعم"), "repetition flag: 1-gram loop")
check("repetition" in importer.compute_flags("قال لي قال لي قال لي قال لي"), "repetition flag: 2-gram loop")
check("repetition" not in importer.compute_flags("نعم نعم ثم لا"), "no repetition on a normal double")
check("latin" in importer.compute_flags("this is english"), "latin flag")
check("latin" not in importer.compute_flags("نص عربي مع word"), "mostly Arabic is not latin")
check("number" in importer.compute_flags("الميزانية 50 ألف"), "digit flag")
check("number" in importer.compute_flags("خمسه ملايين"), "Arabic number word flag")
check(importer.compute_flags("ناقشنا المشروع") == [], "plain line has no flags")

eng = FakeEngine()
progress = []
mid = importer.import_recording(eng, wav, vocab=vocab, on_progress=progress.append)
m = store.get_meeting(mid)
segs = store.list_segments(mid)
check(m["status"] == "done" and m["title"] == "اجتماع" and abs(m["duration_s"] - 58.0) < 0.5, "meeting stored done with duration")
check(len(segs) >= 3, f"got {len(segs)} segments")
check(segs[0]["text"] == "ناقشنا المنصة الجديده" and segs[0]["raw_text"].strip() == "ناقشنا المنصه الجديده", "vocabulary applied to text, raw kept")
check(all(segs[i]["start_s"] <= segs[i + 1]["start_s"] for i in range(len(segs) - 1)), "segments in time order")
check("number" in segs[1]["flags"], "stored number flag")
check("latin" in segs[2]["flags"] and "repetition" in segs[3]["flags"], "stored latin + repetition flags")
check(len(store.search("المنصه")) >= 1, "imported lines are searchable")
check(progress and progress[-1] == 100.0, "progress reaches 100")

# cancel leaves nothing
ev = threading.Event()
ev.set()
before = len(store.list_meetings())
try:
    importer.import_recording(FakeEngine(), wav, cancel=ev, vocab=vocab)
    check(False, "cancelled import should raise")
except importer.ImportCancelled:
    check(len(store.list_meetings()) == before, "cancelled import leaves no meeting")

# failure keeps a 'failed' row
bad = work / "bad.mp3"
bad.write_bytes(b"not audio")
try:
    importer.import_recording(FakeEngine(), bad, vocab=vocab)
    check(False, "bad file should raise")
except Exception:
    check(any(x["status"] == "failed" for x in store.list_meetings()), "failed import is marked failed")

# dictation wins: engine waits while busy
busy = {"on": True}
eng2 = FakeEngine()
t0 = time.time()
threading.Timer(1.0, lambda: busy.update(on=False)).start()
importer.import_recording(eng2, wav, vocab=vocab, is_dictating=lambda: busy["on"])
check(eng2.log and eng2.log[0] - t0 >= 0.9, "first line waited for dictation to finish")

# ALAC m4a (macOS only)
if sys.platform == "darwin" and shutil.which("afconvert"):
    m4a = work / "memo.m4a"
    subprocess.run(["afconvert", "-f", "m4af", "-d", "alac", str(wav), str(m4a)], check=True)
    mid2 = importer.import_recording(FakeEngine(), m4a, vocab=vocab)
    check(len(store.list_segments(mid2)) >= 3, "ALAC m4a imports")
else:
    print("skip: ALAC m4a (needs macOS afconvert)")
shutil.rmtree(work, ignore_errors=True)
print(f"{_n} checks passed")
