"""
Text while the user is still talking.

The engine is not a streaming model, so the newest part of the recording is
transcribed again and again (one short run at a time). When that part grows past
`MAX_OPEN_S`, everything up to a quiet moment is transcribed once more, kept,
and never touched again, so a run stays short however long he talks.

The live text is a preview. When recording stops, the caller transcribes the
whole recording in one go, exactly like normal dictation.
"""

from __future__ import annotations

from typing import Callable

import numpy as np

from .gguf_engine import SAMPLE_RATE, _find_split_point_energy

MIN_NEW_S = 0.6    # less new audio than this: not worth another run
MIN_AUDIO_S = 1.0
MAX_OPEN_S = 16.0  # longest part that is transcribed again
KEEP_OPEN_S = 4.0  # the last seconds stay open: their words may still change
QUIET_PEAK = 0.004


class LiveText:
    def __init__(self, transcribe: Callable[[np.ndarray], str]):
        self._transcribe = transcribe
        self._kept: list[str] = []
        self._kept_until = 0
        self._seen = 0
        self._open_text = ""
        self.runs = 0  # updates that really looked at new audio

    @property
    def text(self) -> str:
        return " ".join(t for t in (*self._kept, self._open_text) if t)

    def update(self, audio: np.ndarray) -> str:
        """`audio` = the whole recording so far, 16 kHz mono. Returns the live text."""
        n = len(audio)
        if n < MIN_AUDIO_S * SAMPLE_RATE or n - self._seen < MIN_NEW_S * SAMPLE_RATE:
            return self.text
        self._seen = n
        self.runs += 1
        if n - self._kept_until > MAX_OPEN_S * SAMPLE_RATE:
            start = self._kept_until + int(MAX_OPEN_S / 2 * SAMPLE_RATE)
            cut = _find_split_point_energy(audio, start, n - int(KEEP_OPEN_S * SAMPLE_RATE))
            self._kept.append(self._run(audio[self._kept_until:cut]))
            self._kept_until = cut
        self._open_text = self._run(audio[self._kept_until:])
        return self.text

    def _run(self, part: np.ndarray) -> str:
        # The model invents words on silence, so a quiet part is never sent to it.
        if not part.size or float(np.max(np.abs(part))) < QUIET_PEAK:
            return ""
        return self._transcribe(part).strip()
