"""
Live typing: the words appear at the cursor while the user is still talking
(settings.live_typing, off by default).

  LiveText (livetext.py)  the text so far, from short repeated engine runs
  StableWords             only the words that two runs in a row agree on
  LiveTyper               types them at the cursor and, at the end, corrects
                          the part that differs from the final text
  LiveSession             the thread that ties them to one recording

The final text is NOT made here: it is the normal transcription of the whole
recording, so it is exactly what Saghi gives with the switch off.

Rules LiveTyper never breaks:
  - It only adds text while the user talks. It removes text once, at the end,
    and only characters it typed itself, after reading them back.
  - Before every step the focused field, the cursor and Saghi's own text must
    be where it left them. Anything else (another window, a moved cursor, a
    key the user typed, a message already sent) ends live typing for good.
  - No Return, Tab or other control character is ever typed.
  - A field that cannot be read back (or a password field, or selected text
    that typing would replace) gets no live text: the normal paste runs.

Keystrokes go straight to the target process (CGEventPostToPid), so they
cannot land in another app and Saghi's own hotkey listener never sees them.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Callable, Optional

import numpy as np

logger = logging.getLogger("saghi.livetype")

HOLD_BACK_WORDS = 1     # the newest word may be cut in half: wait for one more run
TICK_S = 0.15
SETTLE_S = 2.0          # how long a field may take to show what was typed
START_TRIES = 3         # looks at the field before giving up on live typing
_CHUNK_UNITS = 20       # a key event carries at most this many UTF-16 units
_SECURE = "AXSecureTextField"
_TEXT_ROLES = ("AXTextArea", "AXTextField", "AXComboBox")

# Outcomes of LiveTyper.finish()
DONE = "done"          # the field holds the final text
UNUSED = "unused"      # nothing was typed: paste as usual
DETACHED = "detached"  # part of the text is in the field, Saghi let go of it


def units(text: str) -> int:
    """Length the way macOS counts text positions (UTF-16 units)."""
    return len(text.encode("utf-16-le")) // 2


def typeable(text: str) -> str:
    """One line, no control characters: nothing here can press Return or Tab."""
    return "".join(" " if (ord(c) < 32 or c in "\x7f\x85\u2028\u2029") else c for c in text)


def _same(a: Optional[str], b: str) -> bool:
    # Web editors show a typed trailing space as a no-break space.
    return a is not None and a.replace("\u00a0", " ") == b.replace("\u00a0", " ")


def common_words(a: str, b: str) -> str:
    """The start of `a` (typed) that `b` (final) keeps, cut at a word boundary."""
    n = 0
    while n < len(a) and n < len(b) and a[n] == b[n]:
        n += 1
    if n == len(a) or (n == len(b) and a[n].isspace()):
        return a[:n]
    while n and not a[n - 1].isspace():
        n -= 1
    return a[:n].rstrip()


class StableWords:
    """Feed it each new version of the live text; it returns the words to type now."""

    def __init__(self, hold_back: int = HOLD_BACK_WORDS) -> None:
        self._hold = hold_back
        self._last: list[str] = []
        self.sent: list[str] = []

    def feed(self, text: str) -> str:
        words = text.split()
        agreed = 0
        while agreed < len(words) and agreed < len(self._last) and words[agreed] == self._last[agreed]:
            agreed += 1
        self._last = words
        start = self._resume_at(words)
        new = words[start:min(agreed, len(words) - self._hold)]
        self.sent += new
        return " ".join(new)

    def _resume_at(self, words: list[str]) -> int:
        """Where the untyped words begin. Older words may have changed since they were typed.

        Always gives a place: waiting for the typed words to come back as they
        were would stop the live text for the rest of the recording. A word
        missed or doubled here is put right by the correction at the end.
        """
        n = len(self.sent)
        if words[:n] == self.sent:
            return n
        shift = 0  # how far the text has moved against what was typed
        for a, b, size in SequenceMatcher(None, self.sent, words, autojunk=False).get_matching_blocks():
            # one equal word far from its place is a coincidence, not a landmark
            if size >= 2 or (size and abs(b - a - shift) <= 2):
                shift = b - a
        return min(max(n + shift, 0), len(words))


@dataclass
class Caret:
    where: object   # the focused field, comparable with ==
    pos: int
    selected: int


class LiveTyper:
    """Types into the focused field through `field` (AXField, or a fake in tests)."""

    def __init__(self, field, settle_s: float = SETTLE_S, sleep: Callable[[float], None] = time.sleep) -> None:
        self._field = field
        self._settle_s = settle_s
        self._sleep = sleep
        self._where: object = None
        self._start = 0
        self._waiting = ""
        self._tries = 0
        self.typed = ""
        self.active = True

    def append(self, words: str) -> bool:
        words = typeable(words).strip()
        if not self.active or not words:
            return self.active
        if not self.typed:
            words = self._waiting = f"{self._waiting} {words}".strip()
            caret = self._field.caret()
            if caret is None:
                logger.info("Live typing: no usable field yet (%s)", getattr(self._field, "seen", "-"))
            if caret is None and self._tries < START_TRIES:
                self._tries += 1  # an app may need a moment before it answers
                return True
            if caret is None or caret.selected:
                return self._let_go("field not usable for live typing")
            self._where, self._start = caret.where, caret.pos
        elif not self._in_place():
            return self._let_go("the cursor, the window or the text changed")
        return self._type((" " if self.typed else "") + words)

    def finish(self, final: str) -> str:
        """Make the field hold `final` instead of what was typed so far."""
        if not self.typed:
            self.active = False
            return UNUSED
        if not self.active or not self._in_place():
            self._let_go("not in place at the end")
            return DETACHED
        final = typeable(final)
        keep = common_words(self.typed, final)
        extra = self.typed[len(keep):]
        if extra and not self._remove(keep, extra, final[len(keep):]):
            return DETACHED
        if not extra and final[len(keep):] and not self._type(final[len(keep):]):
            return DETACHED
        self.active = False
        return DONE

    # ---- steps -------------------------------------------------------------

    def _in_place(self) -> bool:
        """The cursor stands right after Saghi's own text, in the same field."""
        caret = self._field.caret()
        if caret is None or caret.where != self._where or caret.selected:
            return False
        # Safari-type fields do not count a space at the very end of the text.
        shown = self.typed.rstrip(" ")
        for text in dict.fromkeys((self.typed, shown)):
            n = units(text)
            if caret.pos == self._start + n and _same(self._field.text(self._start, n), text):
                return True
        return False

    def _found_hidden_space(self) -> bool:
        """The space before the cursor was not counted until Saghi typed after it."""
        self._start += 1
        if self._in_place() and _same(self._field.text(self._start - 1, 1), " "):
            return True
        self._start -= 1
        return False

    def _type(self, text: str) -> bool:
        first = not self.typed
        self._field.insert(text)
        self.typed += text
        if self._wait_in_place(first):
            return True
        caret = self._field.caret() if first else None
        if caret is not None and caret == Caret(self._where, self._start, 0) and not _same(self._field.text(self._start, units(text)), text):
            self.typed = ""  # the field ignored the keys: nothing to correct, paste as usual
        return False

    def _wait_in_place(self, first: bool = False) -> bool:
        waited = 0.0
        while not (self._in_place() or (first and self._found_hidden_space())):
            if waited >= self._settle_s:
                return self._let_go("the field did not take the text as typed")
            self._sleep(0.02)
            waited += 0.02
        return True

    def _remove(self, keep: str, extra: str, replacement: str) -> bool:
        """Select exactly `extra` (Saghi's own words), check it, then type over it."""
        at, n = self._start + units(keep), units(extra)
        self._field.select(at, n)
        waited = 0.0
        while True:
            caret = self._field.caret()
            if caret is None or caret.where != self._where:
                return self._let_go("the window changed during the correction")
            if caret.pos == at and caret.selected == n and _same(self._field.text(at, n), extra):
                break
            if waited >= self._settle_s:
                if caret.selected:
                    self._field.select(at + n, 0)  # never leave his text selected
                return self._let_go("the field did not select the text to correct")
            self._sleep(0.02)
            waited += 0.02
        if replacement:
            self._field.insert(replacement)
        else:
            self._field.delete_selection()
        self.typed = keep + replacement
        return self._wait_in_place()

    def _let_go(self, why: str) -> bool:
        if self.active:
            logger.info("Live typing stopped: %s (%d characters typed)", why, len(self.typed))
        self.active = False
        return False


class AXField:
    """The focused text field: read through Accessibility, typed into with key events."""

    def __init__(self) -> None:
        self._element = None
        self._pid = 0
        self.app = "-"
        self.seen = "-"  # app and role of the last field, for the log (never its text)

    def _focused(self):
        from AppKit import NSWorkspace
        from ApplicationServices import (
            AXUIElementCreateApplication,
            AXUIElementCreateSystemWide,
            AXUIElementSetAttributeValue,
            AXUIElementSetMessagingTimeout,
        )

        from .paste_probe import _attr

        system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system, 0.5)
        element = _attr(system, "AXFocusedUIElement")
        if element is None:  # some apps answer only when asked directly
            front = NSWorkspace.sharedWorkspace().frontmostApplication()
            if front is not None:
                app = AXUIElementCreateApplication(front.processIdentifier())
                AXUIElementSetMessagingTimeout(app, 0.5)
                element = _attr(app, "AXFocusedUIElement")
                if element is None:
                    self.app = self._bundle_id(front.processIdentifier())
                    # Chromium and Electron apps show their fields only after this
                    # request; the next look, a second later, can then find them.
                    AXUIElementSetAttributeValue(app, "AXManualAccessibility", True)
        return element

    def caret(self) -> Optional[Caret]:
        from ApplicationServices import (
            AXUIElementGetPid,
            AXUIElementSetMessagingTimeout,
            AXValueGetValue,
            kAXValueCFRangeType,
        )

        from .paste_probe import _attr

        element = self._focused()
        if element is None:
            self.seen = f"no focused field, front app={self.app}"
            return None
        AXUIElementSetMessagingTimeout(element, 0.5)
        err, pid = AXUIElementGetPid(element, None)
        if err != 0:
            return None
        if pid != self._pid:
            self._pid = pid
            self.app = self._bundle_id(pid)
        role, subrole = _attr(element, "AXRole"), _attr(element, "AXSubrole")
        self.seen = f"app={self.app} role={role} subrole={subrole}"
        if subrole == _SECURE or (role not in _TEXT_ROLES and subrole != "AXSearchField"):
            return None
        value = _attr(element, "AXSelectedTextRange")
        if value is None:
            return None
        ok, rng = AXValueGetValue(value, kAXValueCFRangeType, None)
        if not ok:
            return None
        self._element = element
        return Caret(element, int(rng[0]), int(rng[1]))

    @staticmethod
    def _bundle_id(pid: int) -> str:
        from AppKit import NSRunningApplication

        running = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        return (running.bundleIdentifier() if running else None) or "-"

    def text(self, pos: int, n: int) -> Optional[str]:
        from ApplicationServices import (
            AXUIElementCopyParameterizedAttributeValue,
            AXValueCreate,
            kAXValueCFRangeType,
        )

        from .paste_probe import _attr

        if n == 0:
            return ""
        err, part = AXUIElementCopyParameterizedAttributeValue(
            self._element, "AXStringForRange", AXValueCreate(kAXValueCFRangeType, (pos, n)), None
        )
        if err == 0 and isinstance(part, str) and units(part) == n:
            return part
        whole = _attr(self._element, "AXValue")
        if not isinstance(whole, str):
            return None
        return whole.encode("utf-16-le")[2 * pos:2 * (pos + n)].decode("utf-16-le", "replace")

    def select(self, pos: int, n: int) -> None:
        from ApplicationServices import AXUIElementSetAttributeValue, AXValueCreate, kAXValueCFRangeType

        AXUIElementSetAttributeValue(self._element, "AXSelectedTextRange", AXValueCreate(kAXValueCFRangeType, (pos, n)))

    def insert(self, text: str) -> None:
        part = ""
        for ch in text:
            if units(part + ch) > _CHUNK_UNITS:
                self._key(0, part)
                part = ""
            part += ch
        if part:
            self._key(0, part)

    def delete_selection(self) -> None:
        self._key(0x33)  # Delete: removes the checked selection, nothing else

    def _key(self, code: int, text: str = "") -> None:
        import Quartz

        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(None, code, down)
            Quartz.CGEventSetFlags(event, 0)  # a held hotkey must not turn letters into shortcuts
            if text:
                Quartz.CGEventKeyboardSetUnicodeString(event, units(text), text)
            Quartz.CGEventPostToPid(self._pid, event)
        time.sleep(0.008)


class LiveSession:
    """One recording's live typing, on its own thread. start(), stop(), then finish()."""

    def __init__(self, recorder, transcribe: Callable[[np.ndarray], str], field=None) -> None:
        from .livetext import LiveText

        self._recorder = recorder
        self._live = LiveText(transcribe)
        self._words = StableWords()
        self._field = field or AXField()
        self.typer = LiveTyper(self._field)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="saghi-live-typing", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """No more typing. Returns at once; a run in progress ends unused."""
        self._stop.set()

    def finish(self, final: str) -> str:
        """Blocks for a moment (call it off the UI thread). See LiveTyper.finish()."""
        self._stop.set()
        self._thread.join(timeout=30)
        if self._thread.is_alive():
            return DETACHED if self.typer.typed else UNUSED
        try:
            outcome = self.typer.finish(final)
        except Exception:  # noqa: BLE001 -- the text itself is safe in the clipboard
            logger.exception("Live typing: the end correction failed")
            outcome = DETACHED if self.typer.typed else UNUSED
        logger.info("Live typing: app=%s outcome=%s", getattr(self._field, "app", "-"), outcome)
        return outcome

    def _run(self) -> None:
        audio = np.zeros(0, dtype=np.float32)
        seen = 0
        try:
            while not self._stop.wait(TICK_S) and self.typer.active:
                new, seen = self._recorder.read_since(seen)
                if new.size:
                    audio = np.concatenate([audio, new])
                before = self._live.runs
                try:
                    text = self._live.update(audio)
                except Exception as exc:  # noqa: BLE001 -- noise can make one run fail; the next may be fine
                    logger.warning("Live typing: one run failed, going on (%s)", exc)
                    continue
                if self._live.runs == before or self._stop.is_set():
                    continue
                self.typer.append(self._words.feed(text))
        except Exception:  # noqa: BLE001 -- never reaches dictation
            logger.exception("Live typing failed; the full text still comes at the end")
            self.typer.active = False
