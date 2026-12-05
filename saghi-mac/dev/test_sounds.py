"""Start is the rising ding (G5 -> C6); stop is the warm two-note chime (E4 -> C4).

Runs anywhere (reads the committed WAV; plays nothing).
"""
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from saghi.ui import sounds  # noqa: E402

failed = 0


def check(ok: bool, label: str) -> None:
    global failed
    print(("PASS " if ok else "FAIL ") + label)
    failed += not ok


def read(name: str) -> tuple[np.ndarray, int]:
    with wave.open(str(sounds.path_for(name))) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
    return x, sr


def peak_hz(x: np.ndarray, sr: int) -> float:
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.fft.rfftfreq(len(x), 1 / sr)[spec.argmax()])


for name in (sounds.START, sounds.STOP, sounds.DISCARD, sounds.ERROR):
    check(sounds.path_for(name).exists(), f"{name}.wav exists")

x, sr = read(sounds.START)
check(len(x) / sr < 0.6, f"start ding is short (got {len(x) / sr:.2f})")
check(abs(peak_hz(x[: int(sr * 0.09)], sr) - 784) < 30, f"start opens on G5 (got {peak_hz(x[: int(sr * 0.09)], sr):.0f} Hz)")
check(abs(peak_hz(x[int(sr * 0.14):], sr) - 1046.5) < 30, f"start rises to C6 (got {peak_hz(x[int(sr * 0.14):], sr):.0f} Hz)")

x, sr = read(sounds.STOP)
check(1.0 < len(x) / sr < 2.0, f"stop chime lasts about 1.4 s (got {len(x) / sr:.2f})")
head, tail = x[: int(sr * 0.07)], x[int(sr * 0.15): int(sr * 0.5)]
check(abs(peak_hz(head, sr) - 329.6) < 20, f"stop opens on E4 (got {peak_hz(head, sr):.0f} Hz)")
check(abs(peak_hz(tail, sr) - 261.6) < 15, f"stop settles on C4 (got {peak_hz(tail, sr):.0f} Hz)")
check(float(sounds._VOLUMES[sounds.STOP]) <= 0.6, "stop volume stays gentle")

print(f"\n{'ALL PASSED' if not failed else f'{failed} FAILED'}")
sys.exit(1 if failed else 0)
