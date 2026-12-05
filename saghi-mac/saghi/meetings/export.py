"""Export a meeting as Markdown or as a right-to-left HTML page."""

from __future__ import annotations

import html
from typing import Optional

from . import store


def mmss(seconds: float) -> str:
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


SECTION_TITLES = (
    ("summary", "الملخص"),
    ("decisions", "القرارات"),
    ("actions", "المهام"),
    ("open_questions", "أسئلة مفتوحة"),
)


def minutes_items(minutes: Optional[dict], segments: list[dict]):
    """(section title, [(text, start_s or None, first evidence id or None)]) for non-empty sections.
    Rejected items are never included."""
    if not minutes:
        return []
    start = {s["id"]: s["start_s"] for s in segments}
    out = []
    for key, title in SECTION_TITLES:
        rows = []
        for item in minutes.get(key) or []:
            ev = [i for i in item.get("evidence") or [] if i in start]
            text = item.get("text", "")
            if key == "actions":
                who_when = "، ".join(x for x in (item.get("owner"), item.get("due")) if x)
                if who_when:
                    text = f"{text} ({who_when})"
            rows.append((text, start[ev[0]] if ev else None, ev[0] if ev else None))
        if rows:
            out.append((title, rows))
    return out


def to_markdown(meeting: dict, segments: list[dict], minutes: Optional[dict] = None) -> str:
    lines = [f"# {meeting['title']}", "", f"{meeting['created_at'][:10]} · {mmss(meeting['duration_s'])}", ""]
    for title, rows in minutes_items(minutes, segments):
        lines.append(f"## {title}")
        lines += [f"- {t}" + (f" [{mmss(s)}]" if s is not None else "") for t, s, _ in rows]
        lines.append("")
    if minutes:
        lines += ["## النص", ""]
    for s in segments:
        lines.append(f"- **[{mmss(s['start_s'])}]** {store.effective_text(s)}")
    return "\n".join(lines) + "\n"


def to_html(meeting: dict, segments: list[dict], minutes: Optional[dict] = None) -> str:
    notes_html = "".join(
        f"<h2>{html.escape(title)}</h2>\n<ul>\n"
        + "".join(
            f"<li>{html.escape(t)}" + (f' <span class="t" dir="ltr">{mmss(s)}</span>' if s is not None else "") + "</li>\n"
            for t, s, _ in rows
        )
        + "</ul>\n"
        for title, rows in minutes_items(minutes, segments)
    )
    if notes_html:
        notes_html += "<h2>النص</h2>\n"
    rows = "\n".join(
        f'<p><span class="t" dir="ltr">{mmss(s["start_s"])}</span> {html.escape(store.effective_text(s))}</p>'
        for s in segments
    )
    title = html.escape(meeting["title"])
    return (
        '<!DOCTYPE html>\n<html lang="ar" dir="rtl">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{title}</title>\n"
        "<style>body{font-family:-apple-system,'Geeza Pro',sans-serif;max-width:46em;margin:2em auto;"
        "padding:0 1em;line-height:1.9}.t{color:#888;font-size:.85em;margin-inline-end:.6em}"
        "h1{font-size:1.5em}</style>\n</head>\n<body>\n"
        f'<h1>{title}</h1>\n<p dir="ltr" style="text-align:right;color:#888">'
        f"{html.escape(meeting['created_at'][:10])} · {mmss(meeting['duration_s'])}</p>\n{notes_html}{rows}\n</body>\n</html>\n"
    )
