#!/usr/bin/env python3
"""
The optional features wired together (all off by default), driven with fakes
only: no microphone, model, keyboard listener, speaker, CoreAudio, clipboard,
LaunchAgent or real data dir.

  1. settings: the seven fields, their defaults and coercion
  2. every switch off: no new call is made, tones play as before
  3. Fn / paste-last / bar applied at start and live (also from another thread)
  4. mute: every way a recording ends puts the sound back
  5. the island's confirm / cancel buttons, also during a slow mic open
  6. paste the last dictation
  7. the wav's name in the history row
  8. the settings card: rows, Fn warning, shortcut conflicts
  9. the window and app.build(): History, Home, crash recovery, quit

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
from saghi.engine import TranscribeResult  # noqa: E402
from saghi.settings import SettingsManager  # noqa: E402
from saghi.ui import dictation as dictation_module  # noqa: E402
from saghi.ui import sounds, strings  # noqa: E402
from saghi.ui.engine_status import EngineStatusBridge  # noqa: E402

_checks = 0


def check(condition: bool, message: str) -> None:
    global _checks
    assert condition, f"FAILED: {message}"
    _checks += 1
    print(f"ok: {message}")


# ---- fakes -----------------------------------------------------------------

log: list = []  # one ordered trail: tones, mute calls, shortcut registrations


class _FakeListener:
    """Stands in for HotkeyListener: nothing listens to the real keyboard."""

    last: "_FakeListener"

    def __init__(self, combo="ctrl+cmd", **callbacks) -> None:
        self.combo = combo
        self.callbacks = callbacks
        self.calls: list = []
        self.extras: dict = {}
        self.fn = False
        self.paused = False
        _FakeListener.last = self

    def set_combo(self, combo):
        self.combo = combo
        self.calls.append(("set_combo", combo))

    def set_fn_enabled(self, enabled):
        self.fn = enabled
        self.calls.append(("fn", enabled, threading.current_thread() is threading.main_thread()))

    def set_extra(self, name, combo, on_trigger=None):
        self.calls.append(("extra", name, combo, threading.current_thread() is threading.main_thread()))
        if combo is None:
            self.extras.pop(name, None)
        else:
            self.extras[name] = (combo, on_trigger)
        return True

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
NEW = ("fn_key", "paste_last_enabled", "mute_while_dictating", "recording_bar", "retranscribe_button", "home_recent")
d = settings_module.Settings()
check(all(getattr(d, n) is False for n in NEW), "the six switches default to off")
check(d.paste_last_hotkey == "alt+vk:9", "paste-last defaults to Option+V")
bad = settings_module._coerce({**{n: "yes" for n in NEW}, "paste_last_hotkey": "nonsense"})
check(all(getattr(bad, n) is False for n in NEW) and bad.paste_last_hotkey == "alt+vk:9", "bad values fall back")
good = settings_module._coerce({**{n: True for n in NEW}, "paste_last_hotkey": "cmd+vk:11"})
check(all(getattr(good, n) is True for n in NEW) and good.paste_last_hotkey == "cmd+vk:11", "good values are kept")
for reserved in ("cmd+vk:9", "alt", "vk:9", "cmd_r+vk:48"):
    check(settings_module._coerce({"paste_last_hotkey": reserved}).paste_last_hotkey == "alt+vk:9",
          f"a hand-edited {reserved} falls back to Option+V")

# ---- controller ------------------------------------------------------------
engine = _FakeEngine()
engine_status = EngineStatusBridge(engine, poll_ms=3_600_000)
sm = SettingsManager()
sm.update(hotkey="vk:10", tap_to_toggle=True, sound_feedback=True, autopaste=True, save_recordings=False,
          openrouter_enabled=False)

opens: list = []
_real_set_opens = dictation_module.NotchIsland.set_opens
dictation_module.NotchIsland.set_opens = lambda self, v: (opens.append(v), _real_set_opens(self, v))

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
check(hk.calls == [] and opens == [], f"no Fn, extra or bar call at all (got {hk.calls} {opens})")
check(_FakeMute.made == 0, "SystemMute was never constructed")

# ---- 3. live apply -----------------------------------------------------------
print("--- 3. settings applied live ---")
sm.update(fn_key=True)
check(hk.calls == [("fn", True, True)], "Fn switched on once")
sm.update(language="ar")
check(len(hk.calls) == 1, "an unrelated change registers nothing again")
sm.update(paste_last_enabled=True)
check(hk.extras["paste_last"][0] == "alt+vk:9", "paste-last registered")
sm.update(paste_last_hotkey="cmd+vk:9")
check(hk.extras["paste_last"][0] == "cmd+vk:9", "new paste shortcut registered")
sm.update(hotkey="ctrl+cmd")
check("paste_last" not in hk.extras, "a clash with the main shortcut (hand-edited file) is not registered")
sm.update(hotkey="vk:10", paste_last_hotkey="alt+vk:9")
check(hk.extras["paste_last"][0] == "alt+vk:9", "registered again once the clash is gone")
sm.update(paste_last_enabled=False, fn_key=False)
check(hk.extras == {} and hk.fn is False, "both switched off again")
sm.update(recording_bar=True)
check(opens == [True] and controller.indicator.opens, "bar on: the island opens")
sm.update(recording_bar=False)
check(opens == [True, False] and not controller.indicator.opens, "bar off again")
hk.calls.clear()
t = threading.Thread(target=lambda: sm.update(fn_key=True, paste_last_enabled=True))
t.start()
t.join()
check(hk.calls == [], "nothing registered on the other thread")
check(pump(lambda: len(hk.calls) == 2) and all(c[-1] for c in hk.calls), "registered on the main thread")
sm.update(fn_key=False, paste_last_enabled=False)

sm.update(fn_key=True, recording_bar=True, paste_last_enabled=True)
second = dictation_module.DictationController(engine, engine_status, sm)
check(second._hotkey.fn and "paste_last" in second._hotkey.extras and second.indicator.opens,
      "switches that are already on are applied at start")
second.indicator.hide()
sm.update(fn_key=False, recording_bar=False, paste_last_enabled=False)
sm._listeners.remove(second._on_settings_changed)
controller._hotkey = hk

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

# ---- 6. paste the last dictation ----------------------------------------------
print("--- 6. paste last ---")
sm.update(mute_while_dictating=False, paste_last_enabled=True)
trigger = hk.extras["paste_last"][1]
history.clear_all()
log.clear()
pasted.clear()
trigger()
check(pasted == [] and log == [], "nothing happens before the event loop (queued)")
settle()
check(pasted == [] and log == [("tone", ERROR)], "empty history: the error sound only")


def add(source, text):
    return history.add_entry(source=source, language="ar", cleanup_level="light", duration_s=1.0, inference_s=0.0,
                             raw_text=text, text=text)


add("dictation", "الأول")
add("dictation", "الأخير")
add("filejob", "ملف")
add("retry", "إعادة")
count = history.count()
log.clear()
probed.clear()
t = threading.Thread(target=trigger)
t.start()
t.join()
settle()
check(pasted == [(dictation_module.finish_dictation("الأخير"), True)], f"pastes the newest dictation (got {pasted})")
check(history.count() == count and probed == [] and log == [], "no history row, no probe, no sound")
pasted.clear()
for attr, value in (("_busy", True), ("_recording_active", True), ("_open_token", object()), ("_worker", object())):
    old = getattr(controller, attr)
    setattr(controller, attr, value)
    trigger()
    settle()
    setattr(controller, attr, old)
    check(pasted == [], f"ignored while {attr} is set")
fresh()
press()
trigger()
settle()
check(pasted == [], "ignored while recording")
controller._on_cancelled()
sm.update(paste_last_enabled=False)
trigger()
settle()
check(pasted == [], "switch off: a late trigger does nothing")

# ---- 7. recording name -------------------------------------------------------
print("--- 7. recording linked to its row ---")
history.clear_all()
sm.update(save_recordings=True)
fresh()
press()
release(1.0)
done()
row = history.latest()
check(bool(row["audio_filename"]) and (paths.recordings_dir() / row["audio_filename"]).is_file(),
      f"the row names its wav ({row['audio_filename']})")
check(history.recording_for(row) == paths.recordings_dir() / row["audio_filename"], "recording_for finds it")
_real_write = dictation_module.sf.write
dictation_module.sf.write = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
fresh()
press()
release(1.0)
done()
dictation_module.sf.write = _real_write
check(history.count() == 2 and history.latest()["audio_filename"] is None, "wav failed: the row is saved, unnamed")
sm.update(save_recordings=False)
fresh()
press()
release(1.0)
done()
check(history.count() == 3 and history.latest()["audio_filename"] is None, "saving off: no name")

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
sm.update(hotkey="vk:10", paste_last_hotkey="alt+vk:9")
page = SettingsPage(sm)
section = page.section_widget("dictation")
section.resize(600, 1400)
section.show()
settle()
switches = [page.fn_check, page.bar_check, page.mute_check, page.paste_last_check, page.retry_check, page.recent_check]
tops = [s.mapTo(section, s.rect().topLeft()).y() for s in switches]
check(tops == sorted(tops), "rows in the agreed order")
check(not any(s.isChecked() for s in switches), "all off")
check(not page.paste_hotkey_row.isVisible(), "no shortcut row while paste-last is off")
check(not page.fn_warning.isVisible(), "no Fn warning while Fn is off")
page.fn_check.setChecked(True)
check(page.fn_warning.isVisible(), "Fn switched on: warning while the Globe setting is unset")
page.fn_check.setChecked(False)
check(not page.fn_warning.isVisible(), "Fn switched off: the warning goes")
page.fn_check.setChecked(True)
for value, shown in ((0, False), (2, True), (0, False)):
    globe["value"] = value
    section.hide()
    section.show()
    check(page.fn_warning.isVisible() is shown, f"re-read on show: globe action {value}")
page.fn_check.setChecked(False)
for switch, field in zip(switches, ("fn_key", "recording_bar", "mute_while_dictating", "paste_last_enabled",
                                    "retranscribe_button", "home_recent")):
    switch.setChecked(True)
    check(getattr(sm.current, field) is True, f"the switch writes {field}")
check(page.paste_hotkey_row.isVisible() and not page.paste_note.isVisible(), "shortcut row shows, no warning")

page.paste_recorder._finish("vk:10")
check(sm.current.paste_last_hotkey == "alt+vk:9" and page.paste_recorder.hotkey == "alt+vk:9", "clash refused, old kept")
check(page.paste_note.text() == strings.SETTINGS_PASTE_CONFLICT and page.paste_note.isVisible(), "with a message")
for reserved in ("cmd+vk:9", "alt_r", "vk:11"):
    page.paste_recorder._finish(reserved)
    check(sm.current.paste_last_hotkey == "alt+vk:9" and page.paste_recorder.hotkey == "alt+vk:9"
          and page.paste_note.text() == strings.SETTINGS_PASTE_RESERVED, f"{reserved} refused, old kept, with a message")
page.paste_recorder._finish("cmd+vk:11")
check(sm.current.paste_last_hotkey == "cmd+vk:11" and not page.paste_note.isVisible(), "a free shortcut is saved")
page.hotkey_recorder._finish("cmd")
check(sm.current.hotkey == "vk:10" and page.hotkey_recorder.hotkey == "vk:10", "main into a clash: refused")
check(page.hotkey_note.text() == strings.SETTINGS_HOTKEY_CONFLICT_PASTE, "with a message")
page._on_hotkey_reset()  # default ctrl+cmd clashes with the Command shortcut
check(sm.current.hotkey == "vk:10" and page.hotkey_note.text() == strings.SETTINGS_HOTKEY_CONFLICT_PASTE,
      "reset to a clashing default: refused")
page.paste_recorder._finish("alt+vk:9")
page._on_hotkey_reset()
check(sm.current.hotkey == "ctrl+cmd", "reset works when there is no clash")
page.paste_last_check.setChecked(False)
page.hotkey_recorder._finish("alt+cmd")
check(sm.current.hotkey == "alt+cmd", "paste-last off: the main shortcut is free, as before")
page.paste_last_check.setChecked(True)
check(page.paste_note.text() == strings.SETTINGS_PASTE_CONFLICT, "turning on with a clash says so")

captures: list = []
page.hotkey_capture_changed.connect(captures.append)
page.hotkey_recorder.start_recording()
page.paste_recorder.start_recording()
page.hotkey_recorder.cancel_recording()  # offscreen: no focus-out to do it
check(captures and all(captures), f"moving between recorders never unpauses (got {captures})")
page.paste_recorder.cancel_recording()
check(captures[-1] is False, "unpaused once neither records")
page.paste_recorder.start_recording()
page.paste_last_check.setChecked(False)
check(captures[-1] is False and not page.paste_recorder.is_recording, "hiding the recorder unpauses")
section.hide()
for field in ("fn_key", "recording_bar", "mute_while_dictating", "retranscribe_button", "home_recent"):
    sm.update(**{field: False})
sm.update(hotkey="vk:10")

# ---- 9. window and app.build() --------------------------------------------------
print("--- 9. window and app wiring ---")
from saghi import engines  # noqa: E402
from saghi.ui import app as app_module  # noqa: E402
from saghi.ui.history_page import HistoryPage  # noqa: E402
from saghi.ui.home_page import HomePage  # noqa: E402

page_calls: list = []
for cls, method in ((HistoryPage, "set_retry_context"), (HistoryPage, "set_retry_enabled"),
                    (HistoryPage, "set_busy_check"), (HistoryPage, "shutdown"), (HomePage, "set_recent_enabled")):
    real = getattr(cls, method)
    setattr(cls, method, lambda self, *a, _r=real, _n=method: (page_calls.append((_n, a)), _r(self, *a))[1])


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
done_names = [n for n, _ in page_calls]
check(done_names == ["set_retry_context", "set_busy_check"], f"switches off: pages only get their context ({done_names})")
page_calls.clear()
ctx.settings_manager.update(retranscribe_button=True, home_recent=True)
check(page_calls == [("set_retry_enabled", (True,)), ("set_recent_enabled", (True,))], "switched on live")
page_calls.clear()
ctx.settings_manager.update(language="ar")
check(page_calls == [], "not called again for an unrelated change")
ctx.settings_manager.update(retranscribe_button=False, home_recent=False)
check(page_calls == [("set_retry_enabled", (False,)), ("set_recent_enabled", (False,))], "switched off live")
busy = ctx.main_window.history_page._busy_check
for status, expected in (("recording", True), ("processing", True), ("ready", False), ("error", False)):
    ctx.dictation._status = status
    check(busy() is expected, f"busy check while {status}: {expected}")
page_calls.clear()
ctx.quit()
check("shutdown" in [n for n, _ in page_calls], "quit shuts the History page's retry down")
marker.unlink()

print(f"\nALL PASSED ({_checks} checks)")
sys.stdout.flush()
os._exit(0)  # no teardown of the app built above
