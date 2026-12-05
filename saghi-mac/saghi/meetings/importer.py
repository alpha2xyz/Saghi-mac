"""
Import a recording as a meeting.

Any audio/video container is converted to 16 kHz mono WAV with macOS
`afconvert` (reads Voice Memos ALAC m4a, mp3, mp4, caf, aac, ...), falling
back to soundfile for wav/flac. The WAV goes through the normal file-job
path with timestamps, the segments get the current vocabulary applied, and
each line is stored with flags:

  repetition  a word n-gram loop in the line
  latin       mostly Latin letters in an Arabic meeting
  number      a digit or an Arabic number word

Runs on a worker thread (see MeetingImportWorker); dictation always wins:
the engine proxy pauses between lines while `is_dictating()` is true.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import soundfile as sf

from .. import vocabulary
from ..filejobs import FileJob
from . import store

logger = logging.getLogger("saghi.meetings.importer")

AUDIO_EXTENSIONS = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".mp4", ".caf", ".mov", ".aiff")

_NUMBER_WORDS = {
    "صفر", "واحد", "واحدة", "اثنين", "اثنان", "اثنتين", "ثنتين", "ثلاثة", "ثلاث", "اربعة", "اربع", "أربعة", "أربع",
    "خمسة", "خمس", "ستة", "ست", "سبعة", "سبع", "ثمانية", "ثماني", "ثمان", "تسعة", "تسع", "عشرة", "عشر",
    "احدعشر", "إحدى", "احدى", "عشرين", "ثلاثين", "اربعين", "أربعين", "خمسين", "ستين", "سبعين", "ثمانين",
    "تسعين", "مية", "مئة", "مائة", "ميه", "الف", "ألف", "آلاف", "الاف", "مليون", "ملايين", "مليار",
}
_NUMBER_NORM = {store.norm_text(w) for w in _NUMBER_WORDS}
_DIGIT = re.compile(r"[0-9٠-٩۰-۹]")
_ARABIC_LETTER = re.compile(r"[؀-ۿ]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")
_TOKEN = re.compile(r"[\w؀-ۿ]+")


# Long windows cut at real pauses: short pieces lose the sentence context and
# the model guesses (real 6-minute Saudi meeting: 73% word agreement with the
# file-job pieces, 91.5% with these windows). Under the engine's 35 s split.
WINDOW_MAX_S = 28.0
WINDOW_MIN_S = 12.0
WINDOW_MIN_SILENCE_S = 0.5


class ImportCancelled(Exception):
    pass


class ImportError_(Exception):
    """Conversion or transcription failed (message is shown to the user)."""


# ---- conversion ---------------------------------------------------------------


def convert_to_wav(src: Path, dst: Path) -> None:
    """Write `dst` as 16 kHz mono 16-bit WAV."""
    afconvert = shutil.which("afconvert")
    if afconvert:
        proc = subprocess.run(
            [afconvert, "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(src), str(dst)],
            capture_output=True, text=True, timeout=1800,
        )
        if proc.returncode == 0 and dst.exists() and dst.stat().st_size > 44:
            return
        logger.warning("afconvert failed (%s): %s", proc.returncode, proc.stderr.strip()[-200:])
    if src.suffix.lower() in (".wav", ".flac", ".ogg", ".aiff"):
        _convert_with_soundfile(src, dst)
        return
    raise ImportError_(f"cannot read this file type: {src.suffix or src.name}")


def _convert_with_soundfile(src: Path, dst: Path) -> None:
    import soxr

    with sf.SoundFile(str(src)) as f, sf.SoundFile(str(dst), "w", 16000, 1, "PCM_16") as out:
        sr = f.samplerate
        block = sr * 30
        while True:
            data = f.read(block, dtype="float32", always_2d=False)
            if len(data) == 0:
                break
            if data.ndim > 1:
                data = data.mean(axis=1)
            if sr != 16000:
                data = soxr.resample(data.astype(np.float32), sr, 16000)
            out.write(data)


# ---- flags --------------------------------------------------------------------


def has_repetition(text: str) -> bool:
    """True if an n-gram (1-4 words) repeats back to back enough to look like a decoder loop."""
    toks = _TOKEN.findall(text)
    for n, min_reps in ((1, 4), (2, 3), (3, 3), (4, 3)):
        if len(toks) < n * min_reps:
            continue
        i = 0
        while i + n * min_reps <= len(toks):
            gram = toks[i : i + n]
            reps = 1
            j = i + n
            while toks[j : j + n] == gram:
                reps += 1
                j += n
            if reps >= min_reps:
                return True
            i += 1
    return False


def is_mostly_latin(text: str) -> bool:
    latin = len(_LATIN_LETTER.findall(text))
    arabic = len(_ARABIC_LETTER.findall(text))
    total = latin + arabic
    return total >= 4 and latin / total > 0.5


def has_number(text: str) -> bool:
    if _DIGIT.search(text):
        return True
    return any(store.norm_text(t) in _NUMBER_NORM for t in _TOKEN.findall(text))


def compute_flags(text: str, language: str = "ar") -> list[str]:
    flags = []
    if has_repetition(text):
        flags.append("repetition")
    if language == "ar" and is_mostly_latin(text):
        flags.append("latin")
    if has_number(text):
        flags.append("number")
    return flags


# ---- dictation-wins engine proxy ----------------------------------------------


class _YieldingEngine:
    """Wraps the engine so each line waits while a dictation is in progress."""

    def __init__(self, engine, is_dictating: Optional[Callable[[], bool]], cancel: threading.Event):
        self._engine = engine
        self._busy = is_dictating
        self._cancel = cancel

    def transcribe_array(self, *args, **kwargs):
        while self._busy is not None and self._busy():
            if self._cancel.is_set():
                break
            time.sleep(0.25)
        return self._engine.transcribe_array(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._engine, name)


# ---- the import ---------------------------------------------------------------


def import_recording(
    engine,
    source: Path,
    *,
    title: Optional[str] = None,
    language: str = "ar",
    cleanup_level: str = "light",
    is_dictating: Optional[Callable[[], bool]] = None,
    cancel: Optional[threading.Event] = None,
    on_progress: Optional[Callable[[float], None]] = None,
    chunk_s: Optional[float] = None,
    vocab: Optional[vocabulary.Vocabulary] = None,
) -> int:
    """Convert + transcribe `source` and store it. Returns the meeting id."""
    source = Path(source).expanduser()
    if not source.is_file():
        raise ImportError_(f"file not found: {source.name}")
    cancel = cancel or threading.Event()
    vocab = vocab if vocab is not None else vocabulary.Vocabulary.load_merged()

    meeting_id = store.create_meeting(
        title or source.stem, "import", language=language, status="transcribing"
    )
    tmp = Path(tempfile.mkdtemp(prefix="saghi-meeting-"))
    job_dir: Optional[Path] = None
    try:
        wav = tmp / "audio16k.wav"
        convert_to_wav(source, wav)
        info = sf.info(str(wav))
        duration = info.frames / info.samplerate if info.samplerate else 0.0
        store.update_meeting(meeting_id, duration_s=duration)

        job = FileJob(
            _YieldingEngine(engine, is_dictating, cancel),
            wav,
            language=language,
            cleanup_level=cleanup_level,
            timestamps=True,
            chunk_s=chunk_s,
            save_to_history=False,
            cancel_event=cancel,
            data_dir=tmp,  # the job's manifest lives (and dies) with this import
            segment_max_s=WINDOW_MAX_S,
            segment_min_s=WINDOW_MIN_S,
            segment_min_silence_s=WINDOW_MIN_SILENCE_S,
        )
        job_dir = job.job_dir

        def _progress(done, total, percent, elapsed, eta):
            if on_progress:
                on_progress(percent)

        result = job.run(on_progress=_progress)
        if result.cancelled or cancel.is_set():
            raise ImportCancelled()

        rows = []
        for chunk in job.manifest["chunks"]:
            for s in chunk["segments"]:
                raw = (s.get("raw_text") or "").strip()
                text = vocab.apply((s.get("text") or "").strip())
                if not text:
                    continue
                rows.append({
                    "start_s": s["start_s"], "end_s": s["end_s"],
                    "raw_text": raw or text, "text": text,
                    "flags": compute_flags(text, language),
                })
        store.add_segments(meeting_id, rows)
        store.update_meeting(meeting_id, status="done")
        return meeting_id
    except ImportCancelled:
        store.delete_meeting(meeting_id)  # a cancelled import leaves nothing behind
        raise
    except BaseException:
        store.update_meeting(meeting_id, status="failed")
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if job_dir is not None:
            shutil.rmtree(job_dir, ignore_errors=True)
