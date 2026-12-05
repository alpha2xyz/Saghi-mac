"""
Log-only probe for docs/PASTE_LEARNING.md step 0: after a dictation is
pasted, can Saghi read back the text field it pasted into?

One read, on a daemon thread, about half a second after Cmd+V. It logs the
app's bundle id, the field's role, whether the value was readable and
whether it contains the pasted text. It never logs or stores the text.
Password fields are never read. Every failure is swallowed: dictation must
not notice this module. To be removed when step 1 (the real watcher) lands.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Optional

logger = logging.getLogger("saghi.paste_probe")

_DELAY_S = 0.5
_AX_TIMEOUT_S = 0.25
_MAX_VALUE = 20000
_SECURE = "AXSecureTextField"


def classify(role: str, subrole: str, value: Optional[object], pasted: str) -> dict:
    """What the log line says, from what AX returned. Pure, for tests."""
    out = {"role": role or "-", "subrole": subrole or "-", "readable": False, "contains": False, "size": "-"}
    if subrole == _SECURE:
        out["readable"] = "secure-skipped"
        return out
    if not isinstance(value, str):
        return out
    out["readable"] = True
    n = len(value)
    out["size"] = "0" if n == 0 else "<200" if n < 200 else "<2000" if n < 2000 else "<20000" if n <= _MAX_VALUE else "big"
    if n <= _MAX_VALUE:
        want = " ".join((pasted or "").split())
        out["contains"] = bool(want) and want in " ".join(value.split())
    return out


def _attr(element, name):
    from ApplicationServices import AXUIElementCopyAttributeValue

    err, val = AXUIElementCopyAttributeValue(element, name, None)
    return val if err == 0 else None


def _read(pasted: str) -> dict:
    from AppKit import NSRunningApplication
    from ApplicationServices import (
        AXUIElementCreateSystemWide,
        AXUIElementGetPid,
        AXUIElementSetMessagingTimeout,
    )

    system = AXUIElementCreateSystemWide()
    AXUIElementSetMessagingTimeout(system, _AX_TIMEOUT_S)
    focused = _attr(system, "AXFocusedUIElement")
    if focused is None:
        return {"app": "-", "role": "-", "subrole": "-", "readable": "no-focus", "contains": False, "size": "-"}
    AXUIElementSetMessagingTimeout(focused, _AX_TIMEOUT_S)
    err, pid = AXUIElementGetPid(focused, None)
    app = "-"
    if err == 0:
        running = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        app = (running.bundleIdentifier() if running else None) or "-"
    role = _attr(focused, "AXRole") or ""
    subrole = _attr(focused, "AXSubrole") or ""
    value = None if subrole == _SECURE else _attr(focused, "AXValue")
    return {"app": app, **classify(str(role), str(subrole), value, pasted)}


def _run(pasted: str) -> None:
    try:
        time.sleep(_DELAY_S)
        r = _read(pasted)
        logger.info(
            "Paste probe: app=%s role=%s subrole=%s readable=%s contains=%s size=%s",
            r["app"], r["role"], r["subrole"], r["readable"], r["contains"], r["size"],
        )
    except Exception as exc:  # never reaches dictation
        logger.info("Paste probe failed: %s", type(exc).__name__)


def probe(pasted: str) -> None:
    """Start the one-shot probe in the background. Returns at once."""
    try:
        threading.Thread(target=_run, args=(pasted,), name="paste-probe", daemon=True).start()
    except Exception:
        pass
