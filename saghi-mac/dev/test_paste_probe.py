"""Paste probe (docs/PASTE_LEARNING.md step 0): classify() never leaks text, skips password
fields, and dictation calls probe() only after a completed auto-paste. Runs anywhere."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from saghi import paste_probe  # noqa: E402

failed = 0


def check(ok, label):
    global failed
    print(("PASS " if ok else "FAIL ") + label)
    failed += not ok


r = paste_probe.classify("AXTextArea", "", "مرحبا كيف الحال يا لومي", "كيف الحال يا لومي")
check(r["readable"] is True and r["contains"] is True and r["size"] == "<200", f"readable field with the text ({r})")
check("لومي" not in repr(r), "result carries no text")
r = paste_probe.classify("AXTextArea", "", "something else", "كيف الحال")
check(r["readable"] is True and r["contains"] is False, "readable field without the text")
r = paste_probe.classify("AXTextField", "AXSecureTextField", "secret", "secret")
check(r["readable"] == "secure-skipped" and r["contains"] is False, "password field is skipped")
r = paste_probe.classify("AXGroup", "", None, "x")
check(r["readable"] is False, "no value -> not readable")
r = paste_probe.classify("AXTextArea", "", "a  b\nc", "a b c")
check(r["contains"] is True, "whitespace differences ignored")
r = paste_probe.classify("AXTextArea", "", "x" * 30000, "x")
check(r["size"] == "big" and r["contains"] is False, "huge field is not searched")

# probe() never raises, even off macOS (the thread logs and exits)
try:
    paste_probe.probe("نص")
    ok = True
except Exception:
    ok = False
check(ok, "probe() returns without raising")

src = (Path(__file__).resolve().parent.parent / "saghi" / "ui" / "dictation.py").read_text()
i = src.index("paste_probe.probe(")
check("elif settings.autopaste:" in src[i - 120:i], "probe runs only after a completed auto-paste")

print(f"\n{'ALL PASSED' if not failed else f'{failed} FAILED'}")
sys.exit(1 if failed else 0)
