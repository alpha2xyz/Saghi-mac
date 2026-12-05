"""
SQLite store for meetings (tables live in `saghi.db`, see paths.db_path()).

Schema is the shared contract: meetings / segments / segments_fts /
meeting_notes. The `history` table is never touched. One short-lived
connection per call, WAL mode, foreign keys on (so deleting a meeting
cascades to its segments and notes).

Search: queries are normalized word by word like `vocabulary.normalize`
(أ/إ/آ -> ا, ى -> ي, ة -> ه, no diacritics), then matched against the
FTS5 trigram index over `norm_text`. FTS5 trigram needs 3+ characters, so
shorter queries fall back to LIKE on `norm_text`.
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Optional

from ..paths import db_path, ensure_dirs
from ..vocabulary import normalize

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  started_at TEXT,
  title TEXT NOT NULL,
  source TEXT NOT NULL,
  audio_path TEXT,
  duration_s REAL NOT NULL DEFAULT 0,
  language TEXT NOT NULL DEFAULT 'ar',
  folder TEXT,
  attendees TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS segments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  idx INTEGER NOT NULL,
  start_s REAL NOT NULL, end_s REAL NOT NULL,
  track TEXT NOT NULL DEFAULT 'mix',
  speaker TEXT,
  raw_text TEXT NOT NULL,
  text TEXT NOT NULL,
  edited_text TEXT,
  norm_text TEXT NOT NULL,
  flags TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS segments_meeting_idx ON segments(meeting_id, idx);
CREATE VIRTUAL TABLE IF NOT EXISTS segments_fts USING fts5(
  norm_text, content='segments', content_rowid='id', tokenize='trigram'
);
CREATE TABLE IF NOT EXISTS meeting_notes (
  meeting_id INTEGER PRIMARY KEY REFERENCES meetings(id) ON DELETE CASCADE,
  model TEXT NOT NULL, created_at TEXT NOT NULL,
  json TEXT NOT NULL
);
"""

_WORD = re.compile(r"[\w؀-ۿ]+")


def norm_text(text: str) -> str:
    """Normalize a whole text for search: per word, like vocabulary.normalize."""
    return " ".join(normalize(w) for w in _WORD.findall(text or ""))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    ensure_dirs()
    conn = sqlite3.connect(str(db_path()))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.row_factory = sqlite3.Row
        conn.executescript(_SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _meeting(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["attendees"] = json.loads(d.get("attendees") or "[]")
    return d


def _segment(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["flags"] = json.loads(d.get("flags") or "[]")
    return d


def effective_text(seg: dict) -> str:
    """What the user sees: their correction if any, else the cleaned text."""
    return seg["edited_text"] if seg.get("edited_text") is not None else seg["text"]


# ---- meetings ---------------------------------------------------------------


def create_meeting(
    title: str,
    source: str = "import",
    *,
    duration_s: float = 0.0,
    language: str = "ar",
    started_at: Optional[str] = None,
    audio_path: Optional[str] = None,
    folder: Optional[str] = None,
    attendees: Optional[list] = None,
    status: str = "pending",
) -> int:
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO meetings (created_at, started_at, title, source, audio_path, duration_s,"
            " language, folder, attendees, status) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (_now(), started_at, title, source, audio_path, float(duration_s), language, folder,
             json.dumps(attendees or [], ensure_ascii=False), status),
        )
        return int(cur.lastrowid)


def list_meetings() -> list[dict]:
    """Newest first, each with its segment count."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT m.*, (SELECT COUNT(*) FROM segments s WHERE s.meeting_id = m.id) AS segment_count"
            " FROM meetings m ORDER BY m.created_at DESC, m.id DESC"
        ).fetchall()
        return [_meeting(r) for r in rows]


def get_meeting(meeting_id: int) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
        return _meeting(row) if row else None


def update_meeting(meeting_id: int, **fields) -> None:
    allowed = {"title", "status", "duration_s", "folder", "audio_path", "started_at", "language"}
    bad = set(fields) - allowed - {"attendees"}
    if bad:
        raise ValueError(f"cannot update: {sorted(bad)}")
    if "attendees" in fields:
        fields["attendees"] = json.dumps(fields["attendees"], ensure_ascii=False)
    if not fields:
        return
    sets = ", ".join(f"{k}=?" for k in fields)
    with _connect() as conn:
        conn.execute(f"UPDATE meetings SET {sets} WHERE id=?", (*fields.values(), meeting_id))


def delete_meeting(meeting_id: int) -> None:
    """Delete a meeting, its segments (and their FTS rows) and notes."""
    with _connect() as conn:
        for r in conn.execute("SELECT id, norm_text FROM segments WHERE meeting_id=?", (meeting_id,)).fetchall():
            _fts_delete(conn, r["id"], r["norm_text"])
        conn.execute("DELETE FROM meetings WHERE id=?", (meeting_id,))


# ---- segments ---------------------------------------------------------------


def _fts_delete(conn: sqlite3.Connection, seg_id: int, old_norm: str) -> None:
    # External-content FTS5: the delete command needs the OLD indexed value.
    conn.execute("INSERT INTO segments_fts(segments_fts, rowid, norm_text) VALUES('delete', ?, ?)", (seg_id, old_norm))


def _fts_insert(conn: sqlite3.Connection, seg_id: int, norm: str) -> None:
    conn.execute("INSERT INTO segments_fts(rowid, norm_text) VALUES(?, ?)", (seg_id, norm))


def add_segments(meeting_id: int, segments: list[dict]) -> list[int]:
    """
    Insert segments in order. Each dict: start_s, end_s, raw_text, text, and
    optionally idx, track, speaker, flags, edited_text. norm_text is computed
    here from the effective text.
    """
    ids: list[int] = []
    with _connect() as conn:
        for i, s in enumerate(segments):
            edited = s.get("edited_text")
            norm = norm_text(edited if edited is not None else s["text"])
            cur = conn.execute(
                "INSERT INTO segments (meeting_id, idx, start_s, end_s, track, speaker, raw_text, text,"
                " edited_text, norm_text, flags) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (meeting_id, s.get("idx", i), float(s["start_s"]), float(s["end_s"]), s.get("track", "mix"),
                 s.get("speaker"), s["raw_text"], s["text"], edited, norm,
                 json.dumps(s.get("flags", []), ensure_ascii=False)),
            )
            _fts_insert(conn, cur.lastrowid, norm)
            ids.append(int(cur.lastrowid))
    return ids


def list_segments(meeting_id: int) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM segments WHERE meeting_id=? ORDER BY idx", (meeting_id,)).fetchall()
        return [_segment(r) for r in rows]


def get_segment(segment_id: int) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM segments WHERE id=?", (segment_id,)).fetchone()
        return _segment(row) if row else None


def update_segment_edit(segment_id: int, edited_text: Optional[str]) -> None:
    """Save the user's correction (None clears it) and re-index the line for search."""
    with _connect() as conn:
        row = conn.execute("SELECT text, norm_text FROM segments WHERE id=?", (segment_id,)).fetchone()
        if row is None:
            raise KeyError(segment_id)
        new_norm = norm_text(edited_text if edited_text is not None else row["text"])
        _fts_delete(conn, segment_id, row["norm_text"])
        conn.execute("UPDATE segments SET edited_text=?, norm_text=? WHERE id=?", (edited_text, new_norm, segment_id))
        _fts_insert(conn, segment_id, new_norm)


# ---- search -----------------------------------------------------------------


def search(query: str, limit: int = 100) -> list[dict]:
    """
    Segment hits across all meetings, best order first: meeting_id, segment_id,
    idx, start_s, meeting_title, text. Several words must all appear (AND).
    """
    q = norm_text(query)
    if not q:
        return []
    # A leading «ال» is dropped from longer words: substring matching then finds
    # the word with or without it.
    words = [w[2:] if w.startswith("ال") and len(w) > 4 else w for w in q.split()]
    cols = (
        "s.id AS segment_id, s.meeting_id, s.idx, s.start_s, m.title AS meeting_title,"
        " COALESCE(s.edited_text, s.text) AS text"
    )
    with _connect() as conn:
        if all(len(w) >= 3 for w in words):
            match = " AND ".join('"' + w.replace('"', '""') + '"' for w in words)
            rows = conn.execute(
                f"SELECT {cols} FROM segments_fts f JOIN segments s ON s.id=f.rowid"
                " JOIN meetings m ON m.id=s.meeting_id WHERE segments_fts MATCH ?"
                " ORDER BY m.created_at DESC, s.meeting_id, s.idx LIMIT ?",
                (match, limit),
            ).fetchall()
        else:
            like = " AND ".join("s.norm_text LIKE ? ESCAPE '\\'" for _ in words)
            args = ["%" + w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for w in words]
            rows = conn.execute(
                f"SELECT {cols} FROM segments s JOIN meetings m ON m.id=s.meeting_id WHERE {like}"
                " ORDER BY m.created_at DESC, s.meeting_id, s.idx LIMIT ?",
                (*args, limit),
            ).fetchall()
        return [dict(r) for r in rows]


# ---- minutes ----------------------------------------------------------------


def save_notes(meeting_id: int, model: str, minutes: dict) -> None:
    """Store (replace) the checked minutes of a meeting (saghi.minutes output)."""
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO meeting_notes (meeting_id, model, created_at, json) VALUES (?,?,?,?)",
            (meeting_id, model, _now(), json.dumps(minutes, ensure_ascii=False)),
        )


def get_notes(meeting_id: int) -> Optional[dict]:
    """{"model", "created_at", "minutes"} or None."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT model, created_at, json FROM meeting_notes WHERE meeting_id=?", (meeting_id,)
        ).fetchone()
    if row is None:
        return None
    return {"model": row["model"], "created_at": row["created_at"], "minutes": json.loads(row["json"])}
