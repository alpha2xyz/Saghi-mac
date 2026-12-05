"""
Write a meeting's minutes with the local model (saghi.llm + saghi.minutes).

The model only sees the meeting's own lines (user corrections win), every
item must cite line ids, and saghi.minutes' checker moves anything it cannot
find in those lines to "rejected", which is stored but never shown as fact.
The model is unloaded afterwards so dictation keeps its memory.
"""

from __future__ import annotations

import logging
from typing import Optional

from .. import llm as llm_mod
from .. import minutes
from . import store

logger = logging.getLogger("saghi.meetings.notes")


class MinutesUnavailable(RuntimeError):
    """No local model to write minutes with (shown to the user as a hint)."""


def segments_for_minutes(meeting_id: int) -> list[dict]:
    return [
        {"id": s["id"], "start_s": s["start_s"], "end_s": s["end_s"], "speaker": s.get("speaker"),
         "text": store.effective_text(s), "flags": s["flags"]}
        for s in store.list_segments(meeting_id)
    ]


def _vocabulary_words() -> list[str]:
    try:
        from ..vocabulary import Vocabulary

        v = Vocabulary.load_merged()
        return sorted(set(v.rules.values()) | set(v.phrases.values()))
    except Exception:  # noqa: BLE001 -- names are a hint, never required
        return []


def default_backend():
    """The model the owner picked on the Models page, else the automatic pick."""
    from .. import settings

    chosen = settings.load().minutes_model
    if chosen:
        installed = llm_mod.list_models()
        if installed and any(m["name"] == chosen for m in installed):
            return llm_mod.OllamaBackend(chosen)
        logger.info("saved minutes model %r not available, using the automatic pick", chosen)
    found = llm_mod.detect()
    if not found.default:
        raise MinutesUnavailable("no local model")
    return llm_mod.OllamaBackend(found.default)


def write_minutes(meeting_id: int, llm=None) -> dict:
    meeting = store.get_meeting(meeting_id)
    if meeting is None:
        raise ValueError(f"no meeting {meeting_id}")
    backend = llm or default_backend()
    try:
        result = minutes.build_minutes(
            segments_for_minutes(meeting_id), backend,
            attendees=meeting.get("attendees") or [], vocabulary=_vocabulary_words(),
        )
    finally:
        try:
            backend.unload()
        except Exception:  # noqa: BLE001
            logger.debug("model unload failed", exc_info=True)
    store.save_notes(meeting_id, getattr(backend, "model", "local"), result)
    return result
