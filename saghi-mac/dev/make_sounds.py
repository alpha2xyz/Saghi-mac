"""Synthesize Saghi's feedback tones into saghi/ui/assets/sounds/ (run once; output is committed).

Pure sine plucks, generated here so the app ships no third-party audio:
  start.wav    a short rising two-note ding (G5 -> C6), the same recipe as
               the Hermes desktop app's "listening" (wake) chime (MIT)
  stop.wav     a warm two-note chime (E4 -> C4 over C3) with a short room
               tail, the same recipe as the Hermes desktop app's default
               turn-end cue ("Two-note comfort", MIT), redone here in numpy
  discard.wav  a short downward glide (660 -> 392 Hz)
  error.wav    two low taps
"""
import wave
from pathlib import Path

import numpy as np

SR = 48000
OUT = Path(__file__).resolve().parent.parent / "saghi" / "ui" / "assets" / "sounds"


def pluck(freq: float, dur: float = 0.2, attack: float = 0.006, decay: float = 0.028) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    env = np.where(t < attack, t / attack, np.exp(-(t - attack) / decay))
    tone = np.sin(2 * np.pi * freq * t) + 0.18 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t / 0.012)
    return tone * env


def glide(f0: float, f1: float, dur: float = 0.24) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    f = f0 * (f1 / f0) ** (t / dur)
    phase = 2 * np.pi * np.cumsum(f) / SR
    env = np.minimum(t / 0.01, 1) * np.exp(-t / 0.07)
    return np.sin(phase) * env


def _exp_env(n: int, start: int, attack: int, end: int, peak: float) -> np.ndarray:
    """WebAudio-style envelope: exponential rise 0.0001 -> peak, then exponential fall to 0.0001."""
    env = np.zeros(n)
    peak = max(peak, 0.0002)
    a = np.arange(attack) / attack
    env[start:start + attack] = 0.0001 * (peak / 0.0001) ** a
    d = np.arange(end - start - attack) / (end - start - attack)
    env[start + attack:end] = peak * (0.0001 / peak) ** d
    return env


def _voice(n: int, t0: float, freq: float, dur: float, gain: float, attack: float) -> np.ndarray:
    start, att, end = int(SR * t0), int(SR * attack), int(SR * (t0 + dur))
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * freq * (t - t0)) * _exp_env(n, start, att, end, gain)


def _lowpass(x: np.ndarray, f0: float, q_db: float) -> np.ndarray:
    """RBJ biquad low-pass; WebAudio gives a low-pass Q in dB."""
    q = 10 ** (q_db / 20)
    w = 2 * np.pi * f0 / SR
    alpha = np.sin(w) / (2 * q)
    b = np.array([(1 - np.cos(w)) / 2, 1 - np.cos(w), (1 - np.cos(w)) / 2])
    a = np.array([1 + alpha, -2 * np.cos(w), 1 - alpha])
    b, a = b / a[0], a / a[0]
    y = np.zeros_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for i, xi in enumerate(x):
        yi = b[0] * xi + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
        x2, x1, y2, y1 = x1, xi, y1, yi
        y[i] = yi
    return y


def rising_ding() -> np.ndarray:
    """G5 then C6, short and bright: "listening"."""
    n = int(SR * 0.42)
    return (_voice(n, 0.0, 783.99, 0.12, 0.06, 0.008) + _voice(n, 0.1, 1046.5, 0.28, 0.07, 0.008)) * 0.5


def two_note_chime() -> np.ndarray:
    """E4 then C4 (+ C3 underneath) -> low-pass 3.8 kHz -> dry + short noise reverb."""
    n = int(SR * 2.3)
    master = (
        _voice(n, 0.0, 329.63, 0.22, 0.05, 0.03)
        + _voice(n, 0.08, 261.63, 0.52, 0.07, 0.08)
        + _voice(n, 0.08, 130.81, 0.46, 0.02, 0.1)
    ) * 0.48
    tone = _lowpass(master, 3800, 0.32)
    rng = np.random.default_rng(7)  # fixed seed: the committed file is reproducible
    m = int(SR * 1.6)
    impulse = rng.uniform(-1, 1, m) * (1 - np.arange(m) / m) ** 2.6
    impulse *= 0.00125 / np.sqrt(np.mean(impulse ** 2)) * (44100 / SR)  # ConvolverNode normalisation
    size = n + m
    wet = np.fft.irfft(np.fft.rfft(tone, size) * np.fft.rfft(impulse, size), size)[:n]
    out = tone * 0.88 + wet * 0.34
    keep = np.nonzero(np.abs(out) > np.abs(out).max() * 1e-3)[0][-1] + 1
    return out[:keep]


def write(name: str, x: np.ndarray) -> None:
    x = x / np.abs(x).max() * 0.7
    data = (x * 32767).astype("<i2").tobytes()
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write("start.wav", rising_ding())
    write("stop.wav", two_note_chime())
    write("discard.wav", glide(660, 392))
    gap = np.zeros(int(SR * 0.07))
    write("error.wav", np.concatenate([pluck(330, 0.12, decay=0.03), gap, pluck(262, 0.2, decay=0.04)]))
    print("wrote", sorted(p.name for p in OUT.iterdir()))
