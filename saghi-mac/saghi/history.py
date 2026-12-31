"""
SQLite-backed transcript history (`saghi.db` in the data dir, see paths.py).

Kept deliberately simple for a single-process server: one short-lived
connection per call (opened, used, closed), WAL mode so a slow write never
blocks concurrent reads, `check_same_thread=False` not needed since we never
share a connection across threads in the first place.

Schema (one row per completed transcription):

    id             INTEGER PRIMARY KEY
    created_at     TEXT    UTC ISO-8601, e.g. "2026-08-20T12:34:56.789012+00:00"
    source         TEXT    e.g. "api", "cli"
    language       TEXT    "ar" / "en"
    cleanup_level  TEXT    "none" / "light" / "medium"
    duration_s     REAL    audio duration in seconds
    inference_s    REAL    model inference wall time in seconds
    raw_text       TEXT    pre-cleanup transcript
    text           TEXT    cleaned transcript (the primary result)
    audio_filename TEXT    original uploaded filename, NULL if unknown; for
                           "dictation"/"retry" rows, the saved wav in recordings/
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

from .paths import db_path, ensure_dirs, recordings_dir

logger = logging.getLogger("saghi.history")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at     TEXT NOT NULL,
    source         TEXT NOT NULL,
    language       TEXT NOT NULL,
    cleanup_level  TEXT NOT NULL,
    duration_s     REAL NOT NULL,
    inference_s    REAL NOT NULL,
    raw_text       TEXT NOT NULL,
    text           TEXT NOT NULL,
    audio_filename TEXT
);
"""


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    ensure_dirs()
    conn = sqlite3.connect(str(db_path()))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.row_factory = sqlite3.Row
        conn.execute(_SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "source": row["source"],
        "language": row["language"],
        "cleanup_level": row["cleanup_level"],
        "duration_s": row["duration_s"],
        "inference_s": row["inference_s"],
        "raw_text": row["raw_text"],
        "text": row["text"],
        "audio_filename": row["audio_filename"],
    }


def add_entry(
    *,
    source: str,
    language: str,
    cleanup_level: str,
    duration_s: float,
    inference_s: float,
    raw_text: str,
    text: str,
    audio_filename: Optional[str] = None,
) -> dict:
    """Insert one history row and return it (with its assigned id/created_at) as a dict."""
    created_at = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO history
                (created_at, source, language, cleanup_level, duration_s,
                 inference_s, raw_text, text, audio_filename)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                source,
                language,
                cleanup_level,
                duration_s,
                inference_s,
                raw_text,
                text,
                audio_filename,
            ),
        )
        row_id = cur.lastrowid
        row = conn.execute("SELECT * FROM history WHERE id = ?", (row_id,)).fetchone()
        return _row_to_dict(row)


def latest() -> Optional[dict]:
    """Most recent history entry, or None if history is empty."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM history ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return _row_to_dict(row) if row else None


def get_entry(entry_id: int) -> Optional[dict]:
    """One history row by id, or None if it is gone."""
    with _connect() as conn:
        row = conn.execute("SELECT * FROM history WHERE id = ?", (entry_id,)).fetchone()
        return _row_to_dict(row) if row else None


def recent(limit: int = 3, source: str = "dictation") -> list[dict]:
    """The newest `limit` rows of one source, newest first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM history WHERE source = ? ORDER BY id DESC LIMIT ?", (source, limit)
        ).fetchall()
        return [_row_to_dict(r) for r in rows]


# Rows whose audio can be transcribed again: our own recordings. (An "api" or
# "filejob" row's audio_filename is somebody else's file name.)
_RECORDED_SOURCES = ("dictation", "retry")
# Older rows carry no file name: the wav is written right after the row, so it
# is matched by modification time and length.
_LEGACY_MAX_DELAY_S = 2.0
_LEGACY_MAX_LENGTH_DIFF_S = 0.1


def recording_for(entry: dict) -> Optional[Path]:
    """
    The saved wav behind a dictation, or None. A row that names its file gets
    that file (inside recordings/ only) or nothing. A row without a name gets
    the one wav written within 2 s after it with the same length; two
    candidates mean we cannot tell, so None. Never raises.
    """
    if entry.get("source") not in _RECORDED_SOURCES:
        return None
    try:
        folder = recordings_dir()
        name = entry.get("audio_filename")
        if name:
            base = Path(name).name
            if base in ("", ".", ".."):
                return None
            path = folder / base
            return path if path.is_file() else None

        created = datetime.fromisoformat(entry["created_at"]).timestamp()
        duration = float(entry.get("duration_s") or 0.0)
        if duration <= 0 or not folder.is_dir():
            return None
        matches = []
        for path in folder.glob("*.wav"):
            # Time first: only a candidate is opened to read its length.
            if not 0.0 <= path.stat().st_mtime - created <= _LEGACY_MAX_DELAY_S:
                continue
            import soundfile as sf

            if abs(sf.info(str(path)).duration - duration) <= _LEGACY_MAX_LENGTH_DIFF_S:
                matches.append(path)
        return matches[0] if len(matches) == 1 else None
    except Exception:  # noqa: BLE001 -- no recording is better than a broken page
        logger.exception("Could not look for the recording of history row %s", entry.get("id"))
        return None


def search(limit: int = 20, query: str = "") -> list[dict]:
    """
    Most recent `limit` entries, optionally filtered by a case-insensitive
    substring match against `text` OR `raw_text`. Empty query = most recent
    N entries, unfiltered.
    """
    with _connect() as conn:
        if query:
            like = f"%{_escape_like(query)}%"
            rows = conn.execute(
                """
                SELECT * FROM history
                WHERE text LIKE ? ESCAPE '\\' COLLATE NOCASE
                   OR raw_text LIKE ? ESCAPE '\\' COLLATE NOCASE
                ORDER BY id DESC
                LIMIT ?
                """,
                (like, like, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_row_to_dict(r) for r in rows]


def delete_entry(entry_id: int) -> bool:
    """Delete one history row. Returns whether a row was actually removed."""
    with _connect() as conn:
        cur = conn.execute("DELETE FROM history WHERE id = ?", (entry_id,))
        return cur.rowcount > 0


def clear_all() -> int:
    """Delete every history row. Returns how many rows were removed."""
    with _connect() as conn:
        cur = conn.execute("DELETE FROM history")
        return cur.rowcount


def _cutoff(days: int, now: Optional[datetime]) -> str:
    now = now or datetime.now(timezone.utc)
    return (now - timedelta(days=days)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def count_older_than(days: int, now: Optional[datetime] = None) -> int:
    """How many rows prune_older_than(days) would delete (0 for days <= 0)."""
    if days <= 0:
        return 0
    with _connect() as conn:
        row = conn.execute("SELECT COUNT(*) FROM history WHERE created_at < ?", (_cutoff(days, now),)).fetchone()
        return int(row[0])


def prune_older_than(days: int, now: Optional[datetime] = None) -> int:
    """
    Delete rows created more than `days` days ago (settings.py's
    `history_retention_days`). `days <= 0` means keep forever: nothing is
    touched. Returns how many rows were removed.

    created_at is always written by add_entry() as a UTC ISO-8601 string
    with the same fixed format, so a plain string comparison against the
    cutoff in that same format is a correct chronological comparison.
    """
    if days <= 0:
        return 0
    with _connect() as conn:
        cur = conn.execute("DELETE FROM history WHERE created_at < ?", (_cutoff(days, now),))
        return cur.rowcount


def count() -> int:
    """Total number of history rows."""
    with _connect() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM history").fetchone()[0])


def stats() -> dict:
    """
    Read-only usage totals for the Home page: {"entries", "words", "spoken_s"}.

    `spoken_s` sums the stored `duration_s` (audio length). A row with no
    usable duration (<= 0) is estimated as words / 2.3 words per second.
    "retry" rows are the same speech transcribed again, so they do not count.
    """
    words = 0
    spoken = 0.0
    entries = 0
    with _connect() as conn:
        for row in conn.execute("SELECT text, duration_s FROM history WHERE source != 'retry'"):
            n = len((row["text"] or "").split())
            d = row["duration_s"] or 0.0
            entries += 1
            words += n
            spoken += d if d > 0 else n / WORDS_PER_SECOND
    return {"entries": entries, "words": words, "spoken_s": spoken}


WORDS_PER_SECOND = 2.3


def _escape_like(pattern: str) -> str:
    # Escape LIKE metacharacters (% and _) that might appear literally in a
    # user's search query, using backslash as the escape char (declared via
    # ESCAPE '\' in the queries above). SQLite's COLLATE NOCASE handles
    # ASCII case-insensitivity; Arabic has no case distinction so this is
    # sufficient for both languages this app supports.
    return pattern.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
