"""
Live typing (saghi/livetype.py) and its wiring in the dictation controller,
against a fake text field: no real keyboard, clipboard, mic or model.
Run: see dev/mac_session.sh (offscreen, temporary SAGHI_DATA_DIR).
"""

import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from saghi import livetype, settings as settings_module  # noqa: E402
from saghi.livetype import DETACHED, DONE, UNUSED, Caret, LiveTyper, StableWords, common_words, typeable, units  # noqa: E402

failures = 0


def check(ok, name):
    global failures
    print(("PASS " if ok else "FAIL ") + name)
    failures += not ok


class Field:
    """A text field that behaves like macOS reports one (UTF-16 positions)."""

    def __init__(self, before="", after="", nbsp=False, selectable=True, usable=True, deaf=False):
        self.data = (before + after).encode("utf-16-le")
        self.pos, self.sel, self.where = units(before), 0, "field"
        self.nbsp, self.selectable, self.usable, self.deaf = nbsp, selectable, usable, deaf
        self.inserted, self.app = [], "fake"

    @property
    def value(self):
        return self.data.decode("utf-16-le")

    def caret(self):
        return Caret(self.where, self.pos, self.sel) if self.usable else None

    def text(self, pos, n):
        out = self.data[2 * pos:2 * (pos + n)].decode("utf-16-le", "replace")
        return out[:-1] + "\u00a0" if self.nbsp and out.endswith(" ") else out

    def select(self, pos, n):
        if self.selectable:
            self.pos, self.sel = pos, n

    def insert(self, text):
        self.inserted.append(text)
        if self.deaf:
            return
        self.data = self.data[:2 * self.pos] + text.encode("utf-16-le") + self.data[2 * (self.pos + self.sel):]
        self.pos, self.sel = self.pos + units(text), 0

    def delete_selection(self):
        self.insert("")


def typer(field):
    return LiveTyper(field, settle_s=0.1, sleep=lambda s: None)


# ---- words -----------------------------------------------------------------
w = StableWords()
check(w.feed("السلام عليكم كيف") == "", "first run types nothing (no second opinion yet)")
check(w.feed("السلام عليكم كيف حالك اليوم") == "السلام عليكم كيف", "words two runs agree on are typed")
check(w.feed("السلام عليكم كيف حالك") == "", "the last word is held back")
check(w.feed("السلام عليكم كيف حالك يا صديقي العزيز") == "حالك", "then it is typed, once")
w.feed("السلام عليكم كيف حالك يا صديقي العزيز")
check(" ".join(w.sent) == "السلام عليكم كيف حالك يا صديقي", "nothing is typed twice")
w = StableWords(); w.feed("one two three four"); w.feed("one two three four")
w.feed("won two three four five six seven")
check(w.feed("won two three four five six seven") == "four five six", "an older word that changes does not repeat or skip words")
# the typed words all change: the live text goes on from the same place, it never stops for good
w = StableWords(); w.feed("a b c d"); w.feed("a b c d"); w.feed("x y z q r s t")
check(w.feed("x y z q r s t") == "q r s", "typed words all changed: goes on")
w = StableWords(); w.feed("one two three four five six"); w.feed("one two three four five six")
new = "one two and three for fife six seven eight nine"
w.feed(new)
check(w.feed(new) == "six seven eight", "a word added, the last typed ones changed: no stop, nothing doubled")
w = StableWords()
typed = 0
for n in range(6, 200, 3):  # every older word keeps changing, as in a long recording
    words = [f"w{k}" if k > n - 12 or k % 3 else f"v{k}" for k in range(n)]
    w.feed(" ".join(words)); typed = len((w.feed(" ".join(words)), w.sent)[1])
check(typed >= 190, f"a long recording is typed to its end ({typed})")

check(common_words("one two", "one two. ") == "one two", "a full stop is added without deleting")
check(common_words("one two", "one tomorrow") == "one", "a changed word is replaced whole")
check(common_words("one two", "") == "", "empty final keeps nothing")
check(typeable("a\nb\r\tc\u2028d") == "a b  c d", "Return, Tab and line separators become spaces")

# ---- typing ----------------------------------------------------------------
f = Field("كلامي القديم ", " بعده"); t = typer(f)
t.append("السلام عليكم"); t.append("يا test")
check(f.value == "كلامي القديم السلام عليكم يا test بعده", "types at the cursor, between his own words")
check(t.finish("السلام عليكم يا تست. ") == DONE and f.value == "كلامي القديم السلام عليكم يا تست.  بعده",
      "the end correction changes only Saghi's words")
f = Field("قبل ", nbsp=True); t = typer(f); t.append("one two")
check(t.finish("one two ") == DONE and f.value == "قبل one two ", "a web field's no-break space is accepted")


class Safari(Field):
    """Does not count a space at the very end."""

    def caret(self):
        hidden = self.value.endswith(" ") and self.pos == units(self.value)
        return Caret(self.where, self.pos - hidden, self.sel)

    def text(self, pos, n):
        return Field.text(self, pos, n) if pos + n <= units(self.value.rstrip(" ")) else None


f = Safari("take one. "); t = typer(f); t.append("one two"); t.append("three")
check(t.finish("one too three. ") == DONE and f.value == "take one. one too three. ", "Safari's hidden last space: a second dictation works")
f = Field("👍🏼 "); t = typer(f); t.append("one 👍 two three")
check(t.finish("one 👍 to. ") == DONE and f.value == "👍🏼 one 👍 to. ", "emoji positions are counted right")
f = Field("mine "); t = typer(f); t.append("one two")
check(t.finish("") == DONE and f.value == "mine ", "discard takes back only Saghi's words")
f = Field(); t = typer(f); t.append("a\nb"); t.finish("a\nb\n")
check("\n" not in "".join(f.inserted) and "\r" not in "".join(f.inserted), "never types a Return")

for name, change in {
    "cursor moved": lambda f: setattr(f, "pos", 0),
    "other window": lambda f: setattr(f, "where", "other"),
    "he typed a letter": lambda f: f.insert("x"),
    "he selected text": lambda f: f.select(0, 2),
    "message sent, field empty": lambda f: (setattr(f, "data", b""), setattr(f, "pos", 0)),
    "his text before it changed": lambda f: setattr(f, "data", f.data[2:] + b"z\0"),
}.items():
    f = Field("قبل "); t = typer(f); t.append("one two"); change(f)
    seen, n = f.value, len(f.inserted)
    t.append("three"); out = t.finish("one two three. ")
    check(out == DETACHED and f.value == seen and len(f.inserted) == n, f"{name}: nothing more typed or deleted")

f = Field("mine ", usable=False); t = typer(f)
gave_up = [not t.append("one") for _ in range(5)]
check(gave_up[-1] and t.finish("one") == UNUSED and not f.inserted, "unreadable field: normal paste")
f = Field("mine ", usable=False); t = typer(f); t.append("one"); f.usable = True; t.append("two")
check(t.finish("one two") == DONE and f.value == "mine one two", "a field that answers a moment later loses no words")
f = Field("mine"); f.pos, f.sel = 0, 4; t = typer(f)
check(not t.append("one") and t.finish("one") == UNUSED and f.value == "mine", "selected text is never typed over")
f = Field("mine ", deaf=True); t = typer(f)
check(not t.append("one") and t.finish("one") == UNUSED, "a field that ignores the keys: normal paste")
f = Field("mine ", selectable=False); t = typer(f); t.append("one two")
check(t.finish("one tow") == DETACHED and f.value == "mine one two", "cannot select its own words: deletes nothing")

# ---- controller --------------------------------------------------------------
from PySide6.QtWidgets import QApplication  # noqa: E402

import saghi.ui.dictation as dm  # noqa: E402
from saghi import paths  # noqa: E402
from saghi.engine import TranscribeResult  # noqa: E402
from saghi.ui import strings  # noqa: E402
from saghi.ui.engine_status import EngineStatusBridge  # noqa: E402

check(settings_module.Settings().live_typing is False, "the switch is off by default")
check(settings_module._coerce({"live_typing": "yes"}).live_typing is False, "a bad saved value means off")

app = QApplication.instance() or QApplication(sys.argv)
paths.ensure_dirs()
pasted, clips, saved, errors = [], [], [], []
dm.sounds.play = lambda name: None
dm.paste.paste_text = lambda text, autopaste=False: (pasted.append(text), type("R", (), {"pasted": True})())[1]
dm.paste.set_clipboard = lambda text: clips.append(text) or True
dm.paste_probe.probe = lambda text: None
dm.history.add_entry = lambda **kw: saved.append(kw["text"])


class Recorder:
    device_name = None

    def __init__(self): self.n = 0
    def start(self, device=None): ...
    def stop(self): return np.full(32001, 0.01, dtype=np.float32)
    def cancel(self): ...
    def level(self): return np.zeros(0, dtype=np.float32), 0.0

    def read_since(self, chunk):
        self.n += 1
        return np.full(16000, 0.01, dtype=np.float32), self.n


class Engine:
    is_loaded, device, stack_path = True, "cpu", ""
    final = "one two three four. five"

    def transcribe_array(self, audio, sr, language="ar", cleanup_level="light"):
        text = self.final if len(audio) == 32001 else "one two three for five six"
        return TranscribeResult(raw_text=text, text=text, language=language, duration_s=2.0, inference_s=0.0)


class Hotkey:
    combo = "ctrl+cmd"
    def set_combo(self, combo): ...
    def start(self): ...
    def stop(self): ...


engine = Engine()
sm = dm.SettingsManager()
sm.update(sound_feedback=False, autopaste=True, save_recordings=False, live_typing=True, tap_to_toggle=True)
c = dm.DictationController(engine, EngineStatusBridge(engine, poll_ms=3_600_000), sm)
c._hotkey = Hotkey()
shown = c._show_error
c._show_error = lambda message, hide_ms=2500: (errors.append(message), shown(message, hide_ms))
field = None
dm.livetype.AXField = lambda: field
livetype.AXField = lambda: field


def pump(until, limit=6.0):
    end = time.time() + limit
    while not until() and time.time() < end:
        app.processEvents(); time.sleep(0.01)


def take(end, live=True, during=None):
    global field
    field = Field("mine ")
    for box in (pasted, clips, saved, errors):
        box.clear()
    sm.update(live_typing=live)
    c.recorder = Recorder()
    c._on_hold_started(); c._press_time = time.monotonic(); c._on_hold_ended()
    if live:
        pump(lambda: len(field.value) > 8)
    typed = field.value
    if during:
        during()
    if end == "stop":
        c._on_hold_started(); c._on_hold_ended()
    else:
        c._on_cancelled()
    pump(lambda: not c._busy)
    return typed


typed = take("stop")
check(typed.startswith("mine one two three for five") and not c._busy, "words appear before he stops")
check(field.value == "mine one two three four. five. ", "at the end the field holds the normal final text")
check(not pasted and clips == ["one two three four. five. "] and saved == [engine.final], "no second paste; clipboard and history have it all")
fails = [2]
real = Engine.transcribe_array


def flaky(self, audio, sr, **kw):
    if fails[0] and len(audio) != 32001:
        fails[0] -= 1
        raise RuntimeError("output truncated")
    return real(self, audio, sr, **kw)


Engine.transcribe_array = flaky
typed = take("stop")
Engine.transcribe_array = real
check(typed.startswith("mine one") and field.value == "mine one two three four. five. ", "one failed run does not end live typing")
take("stop", during=lambda: setattr(field, "where", "other"))
check(not pasted and clips == ["one two three four. five. "] and saved == [engine.final] and errors == [strings.INDICATOR_LIVE_DETACHED],
      "window changed: full text kept in clipboard and history, and he is told")
take("esc")
check(field.value == "mine " and not pasted and not clips and not saved and not c._busy, "Esc takes the words back")
engine.final = ""
take("stop")
check(field.value == "mine " and not pasted and not clips and not c._busy, "empty final text leaves the field as it was")
engine.final = "one two three four. five"
orig = dm.livetype.LiveSession
dm.livetype.LiveSession = None  # any use would raise
take("stop", live=False)
check(field.value == "mine " and pasted == ["one two three four. five. "] and saved == [engine.final], "switch off: one paste, live code never runs")
sm.update(live_typing=True, autopaste=False)
c.recorder = Recorder(); pasted.clear()
c._on_hold_started(); c._press_time = time.monotonic(); c._on_hold_ended(); c._on_hold_started(); c._on_hold_ended()
pump(lambda: not c._busy)
check(not c._busy and len(pasted) == 1, "auto-paste off: no live typing")
dm.livetype.LiveSession = orig

print("ALL PASS" if not failures else f"{failures} FAILED")
sys.exit(bool(failures))
