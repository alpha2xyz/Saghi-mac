#!/usr/bin/env python3
"""
The optional features wired together (all off by default), driven with fakes
only: no microphone, model, keyboard listener, speaker, CoreAudio, clipboard,
LaunchAgent or real data dir.

  1. settings: the optional fields, their defaults and coercion; old files still load
  2. every switch off: no new call is made, tones play as before
  3. Fn / bar applied at start and live (also from another thread, and mid-recording)
  4. mute: every way a recording ends puts the sound back
  5. the bar's confirm / cancel buttons, also during a slow mic open
  6. Fn as the one dictation key: Home, tray and recorder
  7. a wav that cannot be written loses nothing else
  8. the settings card: rows, Fn warning
  9. the window and app.build(): crash recovery, quit

Run from saghi-mac/:
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) <venv>/bin/python dev/test_batch1_integration.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

assert os.environ.get("SAGHI_DATA_DIR"), "Run with SAGHI_DATA_DIR set to a scratch directory (never the real data dir)"
os.environ["HOME"] = tempfile.mkdtemp(prefix="saghi-test-batch1-home-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SAGHI_KEYCHAIN_SERVICE"] = "Saghi-test-batch1"

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from saghi import history, login_item, paths, recorder, settings as settings_module, system_mute  # noqa: E402
from saghi import hotkey as hotkey_module  # noqa: E402
from saghi import hotkey_spec  # noqa: E402
from saghi.engine import TranscribeResult  # noqa: E402
from saghi.settings import SettingsManager  # noqa: E402
from saghi.ui import dictation as dictation_module  # noqa: E402
from saghi.ui import sounds, strings  # noqa: E402
from saghi.ui.engine_status import EngineStatusBridge  # noqa: E402

_checks = 0
hotkey_spec.fn_supported = lambda: True  # Fn is macOS only; the logic is tested everywhere


def check(condition: bool, message: str) -> None:
    global _checks
    assert condition, f"FAILED: {message}"
    _checks += 1
    print(f"ok: {message}")


# ---- fakes -----------------------------------------------------------------

log: list = []  # one ordered trail: tones, mute calls


class _FakeListener:
    """Stands in for HotkeyListener: nothing listens to the real keyboard."""

    last: "_FakeListener"

    def __init__(self, combo="ctrl+cmd", **callbacks) -> None:
        self.combo = combo
        self.callbacks = callbacks
        self.calls: list = []
        self.fn = False
        self.paused = False
        _FakeListener.last = self

    def set_combo(self, combo):
        self.combo = combo
        self.calls.append(("set_combo", combo))

    def set_fn_enabled(self, enabled):
        self.fn = enabled
        self.calls.append(("fn", enabled, threading.current_thread() is threading.main_thread()))

    def set_paused(self, paused):
        self.paused = paused

    def start(self): ...

    def stop(self): ...


class _FakeMute:
    made = 0

    def __init__(self) -> None:
        _FakeMute.made += 1

    def begin(self, tone=None):
        log.append(("begin", tone))

    def end(self, then=None):
        log.append(("end",))
        if then:
            then()

    def recover(self):
        log.append(("recover",))

    def shutdown(self, timeout_s=1.0):
        log.append(("shutdown", timeout_s))
        return True


def _play(name):
    log.append(("tone", name))
    return f"proc-{name}"


SPEECH = np.full(16000, 0.01, dtype=np.float32)


class _FakeRecorder:
    device_name = None

    def __init__(self, audio=SPEECH, fail=False, delay=0.0, stop_raises=False) -> None:
        self.audio, self.fail, self.delay, self.stop_raises = audio, fail, delay, stop_raises
        self.gate: threading.Event | None = None
        self.stops = self.cancels = 0

    def start(self, device=None):
        if self.gate is not None:
            self.gate.wait(10)
        time.sleep(self.delay)
        if self.fail:
            raise RuntimeError("no mic")

    def stop(self):
        self.stops += 1
        if self.stop_raises:
            raise RuntimeError("stream died")
        return self.audio

    def cancel(self):
        self.cancels += 1

    def level(self):
        return np.zeros(0, dtype=np.float32), 0.0


class _FakeEngine:
    is_loaded = True
    device = "cpu"
    stack_path = ""
    calls = 0

    def transcribe_array(self, audio, sr, language="ar", cleanup_level="light"):
        self.calls += 1
        return TranscribeResult(raw_text="نص", text="نص جديد", language=language, duration_s=1.0, inference_s=0.0)


pasted: list = []
probed: list = []
app = QApplication.instance() or QApplication(sys.argv)
paths.ensure_dirs()

dictation_module.HotkeyListener = _FakeListener
system_mute.SystemMute = _FakeMute
dictation_module.sounds.play = _play
dictation_module.paste.paste_text = lambda text, autopaste=False: pasted.append((text, autopaste)) or type(
    "R", (), {"pasted": True}
)()
dictation_module.paste_probe.probe = lambda text: probed.append(text)
recorder.list_input_devices = lambda refresh=False: []
login_item.is_supported = lambda: False


def pump(until=lambda: False, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if until():
            return True
        time.sleep(0.005)
    return False


def settle(seconds=0.05):
    pump(timeout=seconds)


# ---- 1. settings ------------------------------------------------------------
print("--- 1. settings ---")
NEW = ("fn_key", "mute_while_dictating", "recording_bar", "quick_text_enabled")
d = settings_module.Settings()
check(all(getattr(d, n) is False for n in NEW), "the switches default to off")
bad = settings_module._coerce({n: "yes" for n in NEW})
check(all(getattr(bad, n) is False for n in NEW), "bad values fall back")
good = settings_module._coerce({n: True for n in NEW})
check(all(getattr(good, n) is True for n in NEW), "good values are kept")
# A file written while the two dropped features existed.
settings_module.settings_path().parent.mkdir(parents=True, exist_ok=True)
settings_module.settings_path().write_text(json.dumps(
    {"paste_last_enabled": True, "paste_last_hotkey": "alt+vk:9", "home_recent": True, "fn_key": True, "hotkey": "vk:10"}
), encoding="utf-8")
old = settings_module.load()
check(old.fn_key is True and old.hotkey == "vk:10", "a file with removed keys loads, the rest is kept")
check(not any(k in old.to_dict() for k in ("paste_last_enabled", "paste_last_hotkey", "home_recent")),
      "the removed keys are dropped")
settings_module.settings_path().unlink()

# ---- controller ------------------------------------------------------------
engine = _FakeEngine()
engine_status = EngineStatusBridge(engine, poll_ms=3_600_000)
sm = SettingsManager()
sm.update(hotkey="vk:10", tap_to_toggle=True, sound_feedback=True, autopaste=True, save_recordings=False,
          openrouter_enabled=False)

opens: list = []
_real_set_opens = dictation_module.RecordingBar.set_opens
dictation_module.RecordingBar.set_opens = lambda self, v: (opens.append(v), _real_set_opens(self, v))

controller = dictation_module.DictationController(engine, engine_status, sm)
hk = controller._hotkey
controller.start()


def fresh(**kw) -> _FakeRecorder:
    pump(lambda: not controller._busy and controller._worker is None)
    check_idle = not controller._busy and not controller._recording_active and controller._open_token is None
    assert check_idle, "controller not idle between cases"
    rec = _FakeRecorder(**kw)
    controller.recorder = rec
    log.clear()
    pasted.clear()
    probed.clear()
    engine.calls = 0
    return rec


def press():
    controller._on_hold_started()


def release(held_s):
    controller._press_time = time.monotonic() - held_s
    controller._on_hold_ended()


def done():
    pump(lambda: not controller._busy and controller._worker is None)


# ---- 2. everything off ------------------------------------------------------
print("--- 2. every switch off ---")
controller.recover_muted_audio()
fresh()
press()
release(1.0)
done()
check(log == [("tone", sounds.START), ("tone", sounds.STOP)], f"tones as before, no mute call (got {log})")
fresh()
press()
controller._on_cancelled()
check(log == [("tone", sounds.START), ("tone", sounds.DISCARD)], "cancel tone as before")
fresh(fail=True)
press()
check(log == [("tone", sounds.ERROR)], "error tone as before")
settle()
sm.update(language="ar")
controller.stop()
controller._stopped = False
check(hk.calls == [] and opens == [], f"no Fn or bar call at all (got {hk.calls} {opens})")
check(_FakeMute.made == 0, "SystemMute was never constructed")

# ---- 3. live apply -----------------------------------------------------------
print("--- 3. settings applied live ---")
sm.update(fn_key=True)
check(hk.calls == [("fn", True, True)], "Fn switched on once")
sm.update(language="ar")
check(len(hk.calls) == 1, "an unrelated change registers nothing again")
sm.update(fn_key=False)
check(hk.fn is False and sm.current.hotkey == "vk:10", "switched off again, the shortcut as it was")
sm.update(recording_bar=True)
check(opens == [True] and controller.indicator.opens, "bar on: the bar opens")
sm.update(recording_bar=False)
check(opens == [True, False] and not controller.indicator.opens, "bar off again")
hk.calls.clear()
t = threading.Thread(target=lambda: sm.update(fn_key=True))
t.start()
t.join()
check(hk.calls == [], "nothing registered on the other thread")
check(pump(lambda: len(hk.calls) == 1) and all(c[-1] for c in hk.calls), "registered on the main thread")
sm.update(fn_key=False)

sm.update(fn_key=True, recording_bar=True)
second = dictation_module.DictationController(engine, engine_status, sm)
check(second._hotkey.fn and second.indicator.opens, "switches that are already on are applied at start")
second.indicator.hide()
sm.update(fn_key=False, recording_bar=False)
sm._listeners.remove(second._on_settings_changed)
controller._hotkey = hk

# the key is switched in the middle of a recording: it must still be endable
for was_on in (False, True):
    sm.update(fn_key=was_on)
    label = "Fn switched off" if was_on else "Fn switched on"
    for ending in ("new key", "Esc", "bar"):
        for latched in (True, False):
            rec = fresh()
            press()
            if latched:
                release(0.1)
            sm.update(fn_key=not was_on)
            check(controller._recording_active and controller._latched,
                  f"{label} during a {'latched' if latched else 'held'} recording: it goes on")
            if ending == "new key":
                press()
                release(0.1)
            elif ending == "Esc":
                controller._on_cancelled()
            else:
                controller._on_confirm_clicked()
            done()
            check(not controller._recording_active and not controller._busy, f"... ended by the {ending}")
            sm.update(fn_key=was_on)
sm.update(fn_key=False)

# the old key's "ended" was already queued when the switch flipped
fresh()
press()
sm.update(fn_key=True)
controller._on_hold_ended()
done()
check(not controller._recording_active and not controller._latched, "a late release ends it and leaves nothing latched")
fresh()
press()
check(controller._recording_active, "... so the next press starts a new recording")
controller._on_cancelled()
sm.update(fn_key=False)

# ---- 3b. quick text: two quick taps ------------------------------------------
print("--- 3b. quick text ---")


def double_tap(gap=0.2):
    press()
    release(0.1)
    if controller._tap_began:
        controller._tap_began = time.monotonic() - gap
    press()
    controller._on_hold_ended()
    settle(0.15)
    done()


def texts():
    return [t for t, _auto in pasted]


QUICK = "شكرًا\nتوقيع"
sm.update(quick_text=QUICK)
fresh()
double_tap()
check(QUICK not in texts() and engine.calls == 1, "switch off: a quick second press stops and transcribes, as before")
sm.update(quick_text_enabled=True)
for toggle in (True, False):
    sm.update(tap_to_toggle=toggle)
    fresh(audio=SPEECH[:1600])  # what a 0.1 s tap really captures
    double_tap()
    check(texts() == [QUICK] and engine.calls == 0, f"two quick taps paste the text, no transcription (tap_to_toggle={toggle})")
    check(not controller._recording_active and not controller._busy and not controller._latched, "... and the key is free")
sm.update(tap_to_toggle=True)
fresh()
double_tap(gap=dictation_module.DOUBLE_TAP_S + 0.1)
check(QUICK not in texts() and engine.calls == 1, "a slower second press is a normal dictation")
fresh()
press()
release(1.0)
done()
check(QUICK not in texts() and engine.calls == 1, "holding is a normal dictation")
fresh()
press()
release(0.1)
press()
check(QUICK not in texts(), "nothing is pasted while the key is still down")
controller._on_cancelled()
settle(0.15)
check(QUICK not in texts(), "Esc before the release: nothing is pasted")
controller._on_hold_ended()
settle(0.15)
check(QUICK not in texts(), "... nor after it")
fresh(delay=0.5)
double_tap()
pump(lambda: not controller._busy)
check(texts() == [QUICK] and not controller._busy and not controller._recording_active, "a mic still opening is dropped, the text is pasted")
sm.update(mute_while_dictating=True)
fresh()
double_tap()
check(texts() == [QUICK] and [e[0] for e in log].count("end") == 1, "the sound comes back")
sm.update(mute_while_dictating=False, quick_text="  ")
fresh()
double_tap()
check(engine.calls == 1, "switch on with no text: as before")
sm.update(quick_text_enabled=False, quick_text="")
check(settings_module._coerce({"quick_text": 5}).quick_text == "", "a bad text falls back")

# ---- 4. mute: every exit restores -------------------------------------------
print("--- 4. mute ---")
sm.update(mute_while_dictating=True)


def names():
    return [e[0] if e[0] != "tone" else e[1] for e in log]


def restored(expected: list, label: str) -> None:
    got = names()
    check(got == expected, f"{label} (got {got})")
    check(got.count("begin") == got.count("end") and not controller._muting, f"{label}: nothing left muted")


START, STOP, DISCARD, ERROR = sounds.START, sounds.STOP, sounds.DISCARD, sounds.ERROR

fresh()
press()
check(log == [("tone", START), ("begin", f"proc-{START}")], "mute begins after the start, waiting for its tone")
release(1.0)
done()
restored([START, "begin", "end", STOP], "normal stop: restore, then the stop tone")
fresh()
press()
release(0.1)
press()
done()
restored([START, "begin", "end", STOP], "latched, stopped by the next press")
fresh(audio=np.full(1000, 0.01, dtype=np.float32))
press()
release(1.0)
restored([START, "begin", "end"], "too short")
fresh(audio=np.zeros(16000, dtype=np.float32))
press()
release(1.0)
restored([START, "begin", "end"], "bit-exact silence")
fresh()
press()
controller._on_cancelled()
restored([START, "begin", "end", DISCARD], "Esc / cancel")
fresh()
press()
controller._on_cancel_clicked()
release(1.0)
restored([START, "begin", "end", DISCARD], "cancel button")
fresh()
press()
controller._on_confirm_clicked()
release(1.0)
done()
restored([START, "begin", "end", STOP], "confirm button")
fresh(stop_raises=True)
press()
try:
    release(1.0)
except RuntimeError:
    pass
restored([START, "begin", "end"], "the recorder failing to stop")
controller._busy = False
fresh(fail=True)
press()
restored([ERROR], "open failure: never muted")
fresh()
press()
controller.set_enabled(False)
restored([START, "begin", "end"], "dictation switched off from the menu")
controller.set_enabled(True)
release(1.0)
fresh()
press()
sm.update(mute_while_dictating=False)
restored([START, "begin", "end"], "the mute switch turned off mid-recording")
release(1.0)
done()
check(names() == [START, "begin", "end", STOP], "...and the recording still finishes normally")
sm.update(mute_while_dictating=True)
fresh(audio=np.full(16000, 0.01, dtype=np.float32))
sm.update(sound_feedback=False)
press()
release(1.0)
done()
restored(["begin", "end"], "sounds off: still muted and restored, no tone")
sm.update(sound_feedback=True)

# slow mic open
dictation_module.MIC_OPEN_WAIT_S = 0.02
rec = fresh(delay=0.1)
press()
check("begin" not in names(), "slow open: not muted before the mic answers")
pump(lambda: controller._open_token is None)
check(names() == [START, "begin"], "muted once the recording really starts")
release(1.0)
done()
restored([START, "begin", "end", STOP], "slow open, then stop")
rec = fresh(delay=0.1)
press()
controller._on_cancelled()
done()
restored([DISCARD], "cancelled during a slow open: never muted")
rec = fresh(delay=0.1)
press()
release(1.0)
done()
restored([], "released during a slow open: never muted")
settle(0.1)

# stuck mic
dictation_module.MIC_OPEN_GIVE_UP_S = 0.1
rec = fresh()
rec.gate = threading.Event()
press()
check(pump(lambda: controller._stuck_token is not None), "the open times out")
restored([ERROR], "open timeout: never muted")
token = controller._stuck_token
controller.indicator.confirm_clicked.emit()
controller.indicator.cancel_clicked.emit()
check(names() == [ERROR] and not controller._busy and controller._stuck_token is token and rec.stops == 0,
      "stuck mic: confirm and cancel clicks do nothing")
rec.gate.set()
check(pump(lambda: controller._stuck_token is None), "the late answer is dropped")
restored([ERROR], "late answer from a stuck mic: never muted")
dictation_module.MIC_OPEN_GIVE_UP_S = 6.0

# a forgotten latched recording: the sound comes back at the recorder's own cap
cap = recorder.MAX_DURATION_S
recorder.MAX_DURATION_S = 0.15
rec = fresh()
press()
release(0.1)
settle(0.4)
restored([START, "begin", "end"], "latched past the recording cap: the sound is back")
check(controller._recording_active and controller._latched and rec.stops == 0 and rec.cancels == 0,
      "... and the recording itself goes on")
press()
done()
check(names() == [START, "begin", "end", STOP] and rec.stops == 1, "stopping it later is as usual")
fresh()
press()
release(1.0)  # its timer is still pending
done()
recorder.MAX_DURATION_S = 60.0
fresh()
press()
release(0.1)
settle(0.4)
check(names() == [START, "begin"] and controller._muting, f"an earlier recording's timer leaves a later mute alone (got {names()})")
controller._on_cancelled()
done()
recorder.MAX_DURATION_S = cap

# the listener reports a thrown-away Fn hold from the main thread
rec = fresh()
thread = threading.Thread(target=controller._hold_started_raw.emit)
thread.start()
thread.join()
controller._cancelled_raw.emit()  # before the queued "started" was handled
settle()
check(rec.cancels == 1 and not controller._recording_active and not controller._busy,
      f"a cancel never overtakes the queued start (got {names()})")
rec = fresh()
press()
hk.stop = controller._cancelled_raw.emit  # as the real listener's stop() during an Fn hold
controller.stop()
settle()
del hk.stop
controller.stop()  # app.main() calls it again after _quit()
controller._stopped = False
check(rec.cancels == 1 and names() == [START, "begin", "end", "shutdown"],
      f"quit during an Fn hold: stopped once, nothing fires afterwards (got {names()})")
controller.indicator.hide_indicator()

# ---- 5. confirm / cancel clicks ----------------------------------------------
print("--- 5. buttons ---")
dictation_module.MIC_OPEN_WAIT_S = 0.25
rec = fresh()
press()
release(0.1)
controller.indicator.confirm_clicked.emit()
check(rec.stops == 1 and not controller._latched, "confirm stops a latched recording")
done()
check(engine.calls == 1, "and transcribes once")
rec = fresh()
press()
release(0.1)
check(controller._latched, "a new press after a confirm starts a new (tap) dictation")
press()
done()
check(rec.stops == 1 and engine.calls == 1, "which the next press ends")
rec = fresh()
press()
controller.indicator.confirm_clicked.emit()
release(0.1)
done()
check(rec.stops == 1 and engine.calls == 1 and not controller._latched, "confirm while held: the release does nothing")
controller.indicator.confirm_clicked.emit()
controller.indicator.cancel_clicked.emit()
check(names() == [START, "begin", "end", STOP], "clicks while idle do nothing")
rec = fresh()
press()
release(0.1)
controller.indicator.cancel_clicked.emit()
check(rec.cancels == 1 and rec.stops == 0 and not controller._busy, "cancel discards a latched recording")
fresh()
press()
release(0.1)
check(controller._latched, "and the next press starts a new one")
controller._on_cancelled()

dictation_module.MIC_OPEN_WAIT_S = 0.02
for label, tap in (("tap-latched", True), ("still held", False)):
    rec = fresh(delay=0.15)
    press()
    if tap:
        release(0.1)
    controller._on_confirm_clicked()
    if not tap:
        release(0.1)  # must not latch
    check(not controller._latched and controller._end_requested, f"confirm during a slow open ({label})")
    done()
    check(not controller._latched and engine.calls == 0, f"slow-open confirm ({label}) ends with nothing running")
    restored([], f"slow-open confirm ({label}): never muted")
rec = fresh(delay=0.15)
press()
controller._on_cancel_clicked()
release(0.1)
check(not controller._latched, "cancel while held during a slow open: the release does not latch")
done()
check(rec.cancels == 1, "the late mic is closed again")
dictation_module.MIC_OPEN_WAIT_S = 0.25
rec = fresh()
press()
release(0.1)
check(controller._latched, "the hotkey works normally afterwards")
press()
done()

# ---- 6. one dictation key, everywhere it is shown ----------------------------
print("--- 6. the active key ---")
sm.update(mute_while_dictating=False)
from saghi.ui.home_page import HomePage  # noqa: E402
from saghi.ui.tray import SaghiTray  # noqa: E402

FN_SHOWN = strings.isolate_ltr("Fn")
home = HomePage(sm)
tray = SaghiTray(None, engine_status, lambda: None, controller, settings_manager=sm)


def shown():
    return home.hotkey_cap.text(), tray._hint_action.text()


shown_keys = shown  # the name is reused below
saved = shown()
check("Fn" not in saved[0] + saved[1], "Fn off: Home and tray show the saved shortcut")
sm.update(fn_key=True)
check(FN_SHOWN in shown()[0] and shown()[1] == strings.hotkey_hint("fn") and FN_SHOWN in shown()[1],
      f"Fn on: Home and tray show Fn (got {shown()!r})")
start_home = HomePage(sm)
start_tray = SaghiTray(None, engine_status, lambda: None, controller, settings_manager=sm)
check((start_home.hotkey_cap.text(), start_tray._hint_action.text()) == shown(), "...also when built with Fn already on")
sm.update(fn_key=False)
check(shown() == saved and sm.current.hotkey == "vk:10", "Fn off again: the old shortcut is back at once")
hotkey_spec.fn_supported = lambda: False
hk.calls.clear()
sm.update(fn_key=True)
check(hk.calls == [] and hk.fn is False and shown() == saved, "no Fn on this platform: the shortcut keeps working")
sm.update(fn_key=False)
hotkey_spec.fn_supported = lambda: True

# ---- 7. a failed wav ----------------------------------------------------------
print("--- 7. a wav that cannot be written ---")
history.clear_all()
sm.update(save_recordings=True)
_real_write = dictation_module.sf.write
dictation_module.sf.write = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
fresh()
press()
release(1.0)
done()
dictation_module.sf.write = _real_write
check(history.count() == 1 and not controller._busy, "the text is still saved and the next dictation can start")

# quit
sm.update(mute_while_dictating=True)
fresh()
press()
log.clear()
controller.stop()
check(names() == ["end", "shutdown"] and log[-1][1] == 1.0, f"quit mid-recording restores, bounded (got {log})")
sm._listeners.remove(controller._on_settings_changed)
sm.update(mute_while_dictating=False, save_recordings=False)

# ---- 8. settings card ----------------------------------------------------------
print("--- 8. settings card ---")
from saghi.ui.settings_page import SettingsPage  # noqa: E402

globe = {"value": None}
hotkey_module.globe_key_action = lambda: globe["value"]
sm.update(hotkey="vk:10")
page = SettingsPage(sm)
section = page.section_widget("dictation")
section.resize(600, 1400)
section.show()
settle()


def choose(key):
    page.key_combo.setCurrentIndex(page.key_combo.findData(key))


switches = [page.key_combo, page.bar_check, page.mute_check]
tops = [s.mapTo(section, s.rect().topLeft()).y() for s in switches]
check(tops == sorted(tops), "rows in the agreed order")
check(page.key_combo.currentData() == "custom" and not any(s.isChecked() for s in switches[1:]), "all off")
check(not page.fn_warning.isVisible(), "no Fn warning while Fn is off")
choose("fn")
check(page.fn_warning.isVisible(), "Fn switched on: warning while the Globe setting is unset")
choose("custom")
check(not page.fn_warning.isVisible(), "Fn switched off: the warning goes")
choose("fn")
for value, shown in ((0, False), (2, True), (0, False)):
    globe["value"] = value
    section.hide()
    section.show()
    check(page.fn_warning.isVisible() is shown, f"re-read on show: globe action {value}")
choose("custom")
for switch, field in zip(switches[1:], ("recording_bar", "mute_while_dictating")):
    switch.setChecked(True)
    check(getattr(sm.current, field) is True, f"the switch writes {field}")
    switch.setChecked(False)

check(not page.quick_text_edit.isVisible(), "quick text: no box while it is off")
page.quick_text_check.setChecked(True)
page.quick_text_edit.setPlainText("أدمج")
check(page.quick_text_edit.isVisible() and pump(lambda: sm.current.quick_text == "أدمج"), "... on: the box shows and saves")
page.quick_text_check.setChecked(False)
sm.update(quick_text="")

recorder_widget = page.hotkey_recorder
check(recorder_widget.isVisible() and page.hotkey_reset_btn.isVisible() and page.hotkey_note.isVisible(),
      "Fn off: recorder, reset link and the bare-key warning")
captures: list = []
page.hotkey_capture_changed.connect(captures.append)
recorder_widget.start_recording()
choose("fn")
check(not recorder_widget.isVisible() and not recorder_widget.is_recording and captures[-1] is False,
      "Fn on: recorder hidden, a recording in progress is dropped and the hotkey unpaused")
check(not page.hotkey_reset_btn.isVisible() and not page.hotkey_note.isVisible() and sm.current.hotkey == "vk:10",
      "... no reset link or warning, the saved shortcut untouched")
start_page = SettingsPage(sm)
check(start_page.hotkey_recorder.isHidden() and start_page.key_combo.currentData() == "fn",
      "built with Fn on: recorder hidden from the start")
choose("custom")
check(recorder_widget.isVisible() and page.hotkey_reset_btn.isVisible() and page.hotkey_note.isVisible(),
      "Fn off again: everything back")

# the mic key choice, with hidutil replaced
from saghi import mic_key  # noqa: E402

mic_log: list = []
mic_key.enable = lambda: (mic_log.append("enable"), True)[1]
mic_key.disable = lambda: mic_log.append("disable")
ctl = dictation_module.DictationController(engine, engine_status, sm)
ctl.start()
mic_log.clear()
choose("mic")
check(sm.current.mic_key and not sm.current.fn_key, "mic key chosen: saved")
check(mic_log == ["enable"] and ctl._hotkey.combo == "vk:79", f"... taken from macOS and listened for (got {mic_log})")
check(page.mic_key_note.isVisible() and not page.fn_warning.isVisible() and not recorder_widget.isVisible(),
      "... its note shows, the recorder does not")
check("F5" in shown_keys()[0] and "F5" in shown_keys()[1], "... Home and tray name it")
check("🎤" not in "".join(shown_keys()) and home.hotkey_cap.mic, "... with Apple's microphone symbol, not an emoji")
sm.update(language="ar")
check(mic_log == ["enable"], "an unrelated change does nothing again")
ctl.set_enabled(False)
check(mic_log[-1] == "disable", "dictation off in the tray: the key goes back to macOS")
ctl.set_enabled(True)
check(mic_log[-1] == "enable", "... and on again")
choose("fn")
check(not home.hotkey_cap.mic, "the symbol goes with the key")
check(mic_log[-1] == "disable" and ctl._hotkey.fn and sm.current.fn_key and not sm.current.mic_key, "mic key to Fn")
choose("mic")
check(mic_log[-1] == "enable" and not ctl._hotkey.fn, "Fn to mic key")
ctl._recording_active = True
choose("custom")
check(mic_log[-1] == "disable" and ctl._hotkey.combo == "vk:10" and ctl._latched,
      "back to the saved shortcut; a recording under way stays endable")
ctl._recording_active = ctl._latched = False
choose("mic")
ctl.stop()
check(mic_log[-1] == "disable", "quit gives the key back")
sm._listeners.remove(ctl._on_settings_changed)
choose("custom")
both = settings_module._coerce({"fn_key": True, "mic_key": True})
check(both.fn_key and not both.mic_key, "a file with both keys: Fn wins")
section.hide()
sm.update(hotkey="vk:10")

# ---- 9. window and app.build() --------------------------------------------------
print("--- 9. window and app wiring ---")
from saghi import engines  # noqa: E402
from saghi.ui import app as app_module  # noqa: E402


class _FakeApi:
    def __init__(self, *a, **k): ...

    def start(self): ...

    def stop(self): ...


app_module.ApiServerThread = _FakeApi
engines.make_engine = lambda *a, **k: _FakeEngine()
marker = paths.data_dir() / system_mute.MARKER_NAME
marker.write_text(json.dumps({"dev": {"changed": "mute", "old": 0}}), encoding="utf-8")
log.clear()
made = _FakeMute.made
ctx = app_module.build([])
check(log == [("recover",)] and _FakeMute.made == made + 1, "a leftover marker is recovered at start-up")
ctx.quit()
marker.unlink()

print(f"\nALL PASSED ({_checks} checks)")
sys.stdout.flush()
os._exit(0)  # no teardown of the app built above
