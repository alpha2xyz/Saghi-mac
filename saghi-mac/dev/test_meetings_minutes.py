"""
Meeting minutes wired into the Meetings area (fake model, no network):

  * notes.write_minutes builds checked minutes from the stored lines (user
    corrections win), saves them, and returns them; rejected items are kept
    apart and never shown as facts;
  * no local model -> MinutesUnavailable (the page shows a hint, no crash);
  * the page renders saved minutes with line times, and a time link jumps to
    the line; Markdown/HTML export include the minutes.

Run: QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python3 dev/test_meetings_minutes.py
"""

import json
import os
import sys
import tempfile

os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from saghi import llm as llm_mod  # noqa: E402
from saghi.meetings import export, notes, store  # noqa: E402

failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


class Fake:
    model = "fake-e4b"

    def __init__(self, answer):
        self.answer, self.prompts = answer, []

    def complete(self, prompt, *, json_schema=None, max_tokens=1024):
        self.prompts.append(prompt)
        return json.dumps(self.answer, ensure_ascii=False)

    def unload(self):
        self.unloaded = True


mid = store.create_meeting("اجتماع تجربة", "import", status="done")
ids = store.add_segments(mid, [
    {"start_s": 0.0, "end_s": 20.0, "raw_text": "نبدأ بالخطة الجديدة", "text": "نبدأ بالخطة الجديدة", "flags": []},
    {"start_s": 20.0, "end_s": 45.0, "raw_text": "اتفقنا الميزانية خمسين الف ريال",
     "text": "اتفقنا الميزانية خمسين الف ريال", "flags": ["number"]},
    {"start_s": 45.0, "end_s": 70.0, "raw_text": "سامي يجهز العرض", "text": "سامي يجهز العرض", "flags": []},
])
store.update_segment_edit(ids[2], "سامي يجهز العرض يوم الاحد")

answer = {
    "summary": [{"text": "الميزانية خمسين ألف ريال", "evidence": [ids[1]]},
                {"text": "الميزانية مئة ألف ريال", "evidence": [ids[1]]}],
    "decisions": [{"text": "اعتماد الميزانية خمسين ألف ريال", "evidence": [ids[1]]}],
    "actions": [{"text": "تجهيز العرض", "evidence": [ids[2]], "owner": "سامي", "due": "يوم الاحد"}],
    "open_questions": [],
}
fake = Fake(answer)
res = notes.write_minutes(mid, llm=fake)
check("minutes returned with sections", set(res) >= {"summary", "decisions", "actions", "rejected"})
check("invented amount rejected", any("مئة" in r["text"] for r in res["rejected"])
      and not any("مئة" in s["text"] for s in res["summary"]))
check("correction used as evidence (due date kept)", res["actions"] and res["actions"][0].get("due") == "يوم الاحد")
check("prompt carries the corrected line", "يوم الاحد" in fake.prompts[0])
check("a line flagged only for a number is not marked unclear", not any(f"[{ids[1]}]" in ln and "(unclear)" in ln for ln in fake.prompts[0].splitlines()))
saved = store.get_notes(mid)
check("minutes saved with model name", saved is not None and saved["model"] == "fake-e4b"
      and saved["minutes"]["decisions"])

# no model available
llm_mod.detect = lambda *a, **k: llm_mod.Detected([], None, 16.0)
try:
    notes.write_minutes(mid)
    check("no model raises MinutesUnavailable", False)
except notes.MinutesUnavailable:
    check("no model raises MinutesUnavailable", True)

# export carries the minutes
m = store.get_meeting(mid)
segs = store.list_segments(mid)
md = export.to_markdown(m, segs, saved["minutes"])
check("markdown has minutes and times", "الميزانية خمسين" in md and "00:20" in md and "مئة" not in md)
html = export.to_html(m, segs, saved["minutes"])
check("html has minutes, no rejected items", "اعتماد الميزانية" in html and "مئة" not in html)

# the page
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from saghi.ui.meetings_page import MeetingsPage  # noqa: E402

page = MeetingsPage(engine=None)
page.open_meeting(mid)
text = page.minutes_view.toPlainText()
check("page shows saved minutes", page.minutes_view.isVisible() or page.minutes_view.isVisibleTo(page))
check("page minutes text has item and time", "اعتماد الميزانية" in text and "00:20" in text)
check("rejected items not shown as facts", "مئة" not in text)
page._on_minutes_link(f"seg:{ids[2]}")
cur = page.lines.currentItem()
check("time link jumps to the line", cur is not None and "يوم الاحد" in cur.text())
check("minutes button exists", page.minutes_button.text() != "")

print("\nFAILED: " + ", ".join(failures) if failures else "\nALL PASSED")
sys.exit(1 if failures else 0)
