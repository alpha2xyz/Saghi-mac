"""
What the «النماذج» (Models) page lists and changes. Plain Python, no Qt.

Transcription: the speech models actually on disk that the engine can load
(the bundled .gguf files, plus the PyTorch folder on developer machines).
The choice is stored in the same settings the Home page already uses
(engine / gguf_variant / gguf_model), so both always agree.

Minutes: the local Ollama models (llm.list_models) and the owner's pick
(settings.minutes_model). "" = automatic, which is what happened before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from . import engines, gguf_engine, llm

PYTORCH_ID = "pytorch"


def _label(path: Path) -> str:
    n = path.name
    for suffix, text in (("Q6_K.gguf", "Q6_K · سريع"), ("Q8_0.gguf", "Q8_0 · كامل")):
        if n.endswith(suffix):
            return text
    return n


def transcription_models() -> list:
    """[{"id", "label", "size", "kind"}]: id is the file path (or "pytorch")."""
    out = []
    for f in gguf_engine._bundled_models():
        p = Path(f)
        try:
            size = p.stat().st_size
        except OSError:
            size = 0
        out.append({"id": str(p), "label": _label(p), "size": size, "kind": "gguf"})
    if engines.pytorch_available():
        out.append({"id": PYTORCH_ID, "label": "PyTorch", "size": 0, "kind": "pytorch"})
    return out


def active_transcription_id(s) -> Optional[str]:
    """The id of the model the saved settings select, or None if it is not on disk."""
    choice = engines.model_choice(s)
    if choice == "pytorch":
        return PYTORCH_ID
    if s.gguf_model:
        return str(Path(s.gguf_model).expanduser())
    p = gguf_engine.find_model(None, choice)
    return str(p) if p else None


def apply_transcription(sm, model_id: str, engine=None) -> bool:
    """Save the choice; returns True when it already applies from the next take.

    A GGUF engine swaps its file under its own lock, so a dictation in progress
    finishes with the old model. Anything else (PyTorch, or no live engine)
    takes effect after a restart.
    """
    if model_id == PYTORCH_ID:
        sm.update(engine="pytorch", gguf_model="")
        return False
    p = Path(model_id)
    if p.name.endswith("Q6_K.gguf"):
        sm.update(engine="gguf", gguf_model="", gguf_variant="fast")
    elif p.name.endswith("Q8_0.gguf"):
        sm.update(engine="gguf", gguf_model="", gguf_variant="full")
    else:
        sm.update(engine="gguf", gguf_model=str(p))
    if hasattr(engine, "set_model"):
        engine.set_model(p)
        return True
    return False


def minutes_models(timeout: float = 2.0):
    """(models, recommended): models is None when Ollama is not running.

    Each model is {"name", "size"}; recommended is llm.detect's pick or None.
    """
    found = llm.list_models(timeout=timeout)
    if found is None:
        return None, None
    names = [m["name"] for m in found]
    return found, llm.pick_default(names, llm.ram_gb())


def active_minutes_model(s, models, recommended) -> Optional[str]:
    """What notes.default_backend would use for these installed models."""
    names = [m["name"] for m in models or []]
    if s.minutes_model and s.minutes_model in names:
        return s.minutes_model
    return recommended


def format_size(n: int) -> str:
    if n < 1024 ** 2:  # nothing worth a number
        return ""
    gb = n / 1024 ** 3
    return f"{gb:.1f} GB" if gb >= 1 else f"{n / 1024 ** 2:.0f} MB"
