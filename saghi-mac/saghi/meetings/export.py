"""Export a meeting as Markdown or as a right-to-left HTML page."""

from __future__ import annotations

import html

from . import store


def mmss(seconds: float) -> str:
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


def to_markdown(meeting: dict, segments: list[dict]) -> str:
    lines = [f"# {meeting['title']}", "", f"{meeting['created_at'][:10]} · {mmss(meeting['duration_s'])}", ""]
    for s in segments:
        lines.append(f"- **[{mmss(s['start_s'])}]** {store.effective_text(s)}")
    return "\n".join(lines) + "\n"


def to_html(meeting: dict, segments: list[dict]) -> str:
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
        f"{html.escape(meeting['created_at'][:10])} · {mmss(meeting['duration_s'])}</p>\n{rows}\n</body>\n</html>\n"
    )
