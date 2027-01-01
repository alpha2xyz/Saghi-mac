#!/usr/bin/env python3
"""
Fn as the dictation key (in place of the shortcut), own-process events and
failure safety. Synthetic keys and a fake timer; on macOS also real CGEvent
objects through the listener's _handle_message. No listener is ever started, so
no event tap is created.

Run:
    PYTHONPATH=. <venv>/bin/python dev/test_hotkey_extra.py
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time

from pynput import keyboard
from pynput.keyboard import Key, KeyCode

from saghi import hotkey
from saghi.hotkey import FnStateMachine, HotkeyListener, HotkeyStateMachine, globe_key_action
from saghi.hotkey_labels import hotkey_label
from saghi.hotkey_spec import parse_hotkey

logging.disable(logging.CRITICAL)  # the failure tests log on purpose
_checks = 0


def check(cond: bool, msg: str) -> None:
    global _checks
    assert cond, f"FAILED: {msg}"
    _checks += 1
    print(f"ok: {msg}")


class Timers:
    """Fake timer factory: `fire()` runs the newest timer if it was not cancelled."""

    def __init__(self):
        self.made = []

    def __call__(self, delay, fn):
        outer = self

        class _T:
            def __init__(self):
                self.delay, self.fn, self.cancelled = delay, fn, False

            def start(self):
                outer.made.append(self)

            def cancel(self):
                self.cancelled = True

        return _T()

    def fire(self):
        if self.made and not self.made[-1].cancelled:
            self.made[-1].fn()


FN, DELETE, A, V, SECTION = (KeyCode.from_vk(n) for n in (63, 51, 0, 9, 10))
GLOBE = KeyCode.from_vk(179)


def listener(combo="ctrl+cmd", fn=True):
    ev: list = []
    timers = Timers()
    hk = HotkeyListener(
        combo,
        on_hold_started=lambda: ev.append("start"),
        on_hold_ended=lambda: ev.append("end"),
        on_cancelled=lambda: ev.append("cancel"),
        on_escape=lambda: ev.append("esc"),
        timer_factory=timers,
    )
    if fn:
        hk.set_fn_enabled(True)
    return hk, ev, timers


def down(hk, *keys):
    for k in keys:
        hk._on_press(k)


def up(hk, *keys):
    for k in keys:
        hk._on_release(k)


# ---- 1. names -----------------------------------------------------------------
print("--- names ---")
check(parse_hotkey("fn") is None and parse_hotkey("vk:63") is None, "parse_hotkey still rejects fn and vk:63")
check(isinstance(HotkeyStateMachine("fn"), FnStateMachine), "HotkeyStateMachine('fn') is the Fn machine")
for bad in ("fn", "vk:63"):
    try:
        HotkeyListener(bad)
        check(False, f"{bad} refused as the primary")
    except ValueError:
        check(True, f"{bad} refused as the primary")
hk, ev, t = listener(fn=False)
try:
    hk.set_combo("fn")
    check(False, "set_combo('fn') refused")
except ValueError:
    check(hk.combo == "ctrl+cmd", "set_combo('fn') refused, the old combo stays")
check(hotkey_label("fn") == "Fn", "label for fn")

# ---- 2. Fn --------------------------------------------------------------------
print("--- Fn ---")
hk, ev, t = listener()
down(hk, FN)
check(ev == [] and t.made[-1].delay == 0.2, "Fn down: nothing yet, a 200 ms timer")
up(hk, FN)
check(ev == ["start", "end"] and t.made[-1].cancelled, "Fn tap: start then end at once")
ev.clear()
down(hk, FN)
t.fire()
check(ev == ["start"], "Fn held 200 ms: start")
up(hk, FN)
check(ev == ["start", "end"], "release after the start: end")

ev.clear()
down(hk, FN, DELETE)
check(t.made[-1].cancelled, "Fn+Delete before 200 ms cancels the timer")
t.made[-1].fn()  # it had already fired and was waiting
up(hk, DELETE, FN)
check(ev == [], "Fn+Delete before 200 ms: nothing at all")
down(hk, FN)
t.fire()
down(hk, DELETE, A)
up(hk, DELETE, A, FN)
check(ev == ["start", "cancel"], "Fn+Delete after the start: one cancel, no end")
for key, name in ((Key.shift, "a modifier"), (Key.esc, "Esc"), (Key.left, "an arrow"), (None, "an unknown key")):
    ev.clear()
    down(hk, FN, key)
    up(hk, key, FN)
    check(ev == (["esc"] if key is Key.esc else []), f"Fn + {name} before the start: no dictation")
ev.clear()
down(hk, A, FN)
up(hk, FN, A)
check(ev == [], "a key already held when Fn goes down: not alone, nothing")
ev.clear()
down(hk, FN, GLOBE)
up(hk, GLOBE)
check(not t.made[-1].cancelled, "keycode 179 does not cancel a pending Fn")
t.fire()
down(hk, GLOBE)
up(hk, GLOBE, FN)
check(ev == ["start", "end"], "keycode 179 does not cancel an Fn hold")

for name, stopper in (("stop", lambda h: h.stop()), ("pause", lambda h: h.set_paused(True)),
                      ("fn off", lambda h: h.set_fn_enabled(False))):
    hk, ev, t = listener()
    down(hk, FN)
    stopper(hk)
    check(t.made[-1].cancelled, f"{name}: timer cancelled")
    t.made[-1].fn()
    check(ev == [], f"{name}: a late timer emits nothing")

hk, ev, t = listener()
hk.set_paused(True)
down(hk, FN)
up(hk, FN)
check(ev == [] and not t.made, "paused: Fn ignored")
hk.set_paused(False)
down(hk, FN)
up(hk, FN)
check(ev == ["start", "end"], "resumed: Fn works")
hk, ev, t = listener(fn=False)
hk.set_paused(True)
hk.set_fn_enabled(True)
down(hk, FN)
up(hk, FN)
check(ev == [], "Fn switched on while paused starts paused")

# the hold is thrown away under the controller's feet: it must hear about it
# (switching Fn off is different, see "one dictation key")
for name, stopper in (("stop", lambda h: h.stop()), ("pause", lambda h: h.set_paused(True))):
    hk, ev, t = listener()
    down(hk, FN)
    t.fire()
    stopper(hk)
    up(hk, FN)
    check(ev == ["start", "cancel"], f"{name} during an Fn hold: one cancel (got {ev})")
    hk, ev, t = listener(fn=False)
    down(hk, Key.ctrl, Key.cmd)
    stopper(hk)
    check(ev == ["start"], f"{name} during a primary hold: nothing new, as before")

hk, ev, t = listener()
real_class = hotkey._listener_class


class _Silent:
    def __init__(self, **_kw): ...

    def start(self): ...

    def stop(self): ...

    def join(self, timeout=None): ...


hotkey._listener_class = lambda _kb, _owner=None: _Silent
try:
    hk.start()
    down(hk, FN)
    t.fire()
    hk.stop()
    hk.start()
    check(ev == ["start", "cancel"], f"a listener restart during an Fn hold: cancelled (got {ev})")
    hk.stop()
finally:
    hotkey._listener_class = real_class

# a timer of an earlier press that had already fired when the key went down again
hk, ev, t = listener()
down(hk, FN)
up(hk, FN)
ev.clear()
down(hk, FN)
t.made[-2].fn()
check(ev == [], f"a late timer after a re-press does nothing (got {ev})")
t.fire()
check(ev == ["start"], "... the new press's own timer starts it")

for primary in ("ctrl+cmd", "vk:10"):
    hk, ev, t = listener(primary, fn=False)
    held = (Key.ctrl, Key.cmd) if primary == "ctrl+cmd" else (SECTION,)
    down(hk, *held)
    down(hk, GLOBE)
    up(hk, GLOBE)
    check(ev == ["start"] and not hk.should_suppress(179, True), f"keycode 179 does not cancel a {primary} hold")
    up(hk, *held)
    check(ev == ["start", "end"], "... which ends normally")

got: list = []
real = FnStateMachine(on_hold_started=lambda: got.append("start"), on_hold_ended=lambda: got.append("end"))
real.handle_press(FN)
time.sleep(0.35)
real.handle_release(FN)
check(got == ["start", "end"], "the real threading.Timer starts the hold")
check(not any(isinstance(x, threading.Timer) and x.is_alive() for x in threading.enumerate()), "no timer thread left")

# ---- 3. one dictation key ---------------------------------------------------------
print("--- one dictation key ---")
for primary, held in (("ctrl+cmd", (Key.ctrl, Key.cmd)), ("vk:10", (SECTION,))):
    hk, ev, t = listener(primary)
    down(hk, *held)
    up(hk, *held)
    check(ev == [] and not t.made, f"Fn on: pressing {primary} starts nothing")
    down(hk, FN)
    t.fire()
    up(hk, FN)
    check(ev == ["start", "end"], "... and Fn starts")

    hk, ev, t = listener(primary, fn=False)
    down(hk, FN)
    up(hk, FN)
    check(ev == [] and not t.made, f"Fn off: Fn does nothing ({primary})")
    down(hk, *held)
    up(hk, *held)
    check(ev == ["start", "end"], "... and the shortcut works")

    ev.clear()
    hk.set_fn_enabled(True)
    down(hk, *held)
    up(hk, *held)
    check(ev == [], f"switched to Fn live: {primary} is inert")
    down(hk, FN)
    up(hk, FN)
    check(ev == ["start", "end"] and hk.combo == primary, "... Fn works and the saved shortcut is untouched")
    ev.clear()
    hk.set_fn_enabled(False)
    down(hk, FN)
    up(hk, FN)
    down(hk, *held)
    up(hk, *held)
    check(ev == ["start", "end"], f"switched back live: {primary} again, Fn nothing")

# the key that was dictating is switched away mid-hold: no callback (the
# controller keeps the recording), and its release means nothing
hk, ev, t = listener()
down(hk, FN)
t.fire()
hk.set_fn_enabled(False)
up(hk, FN)
check(ev == ["start"], f"Fn switched off during its hold: forgotten silently (got {ev})")
down(hk, Key.ctrl, Key.cmd)
up(hk, Key.ctrl, Key.cmd)
check(ev == ["start", "start", "end"], "... the shortcut can end the recording")
hk, ev, t = listener(fn=False)
down(hk, Key.ctrl, Key.cmd)
hk.set_fn_enabled(True)
up(hk, Key.cmd, Key.ctrl)
check(ev == ["start"], "Fn switched on during a shortcut hold: its release means nothing")
down(hk, FN)
up(hk, FN)
check(ev == ["start", "start", "end"], "... Fn can end the recording")

# latched: nothing is held, the new key stops it
hk, ev, t = listener(fn=False)
down(hk, Key.ctrl, Key.cmd)
up(hk, Key.ctrl, Key.cmd)
ev.clear()
hk.set_fn_enabled(True)
down(hk, FN)
up(hk, FN)
check(ev == ["start", "end"], "latched with the shortcut, stopped with Fn")

hk, ev, t = listener()
down(hk, Key.esc)
down(hk, Key.esc)
up(hk, Key.esc)
down(hk, Key.esc)
up(hk, Key.esc)
check(ev == ["esc", "esc"], f"Fn on: Esc still reported once per press (got {ev})")
ev.clear()
down(hk, FN)
t.fire()
down(hk, Key.esc)
up(hk, Key.esc, FN)
check(ev == ["start", "esc", "cancel"], f"Esc during an Fn hold: discarded (got {ev})")

hk, ev, t = listener("vk:10", fn=False)
check(hk.needs_intercept and hk.should_suppress(10, True) and hk.should_suppress(10, False), "Fn off: the key is swallowed")
hk.set_fn_enabled(True)
check(not hk.needs_intercept and not hk.should_suppress(10, True), "Fn on: the saved key types again")
hk.set_fn_enabled(False)
down(hk, SECTION)
check(hk.should_suppress(10, True), "switched back while the key goes down: swallowed")
hk.set_fn_enabled(True)
hk.set_fn_enabled(False)
check(not hk._state._swallowed, "a switch forgets what was swallowed")

# ---- 6. failures stay inside ------------------------------------------------------
print("--- exceptions ---")


def boom(*_a):
    raise RuntimeError("boom")


hk = HotkeyListener("ctrl+cmd", on_hold_started=boom, on_hold_ended=boom, timer_factory=(t := Timers()))
down(hk, Key.ctrl, Key.cmd)
up(hk, Key.ctrl, Key.cmd)
hk.set_fn_enabled(True)
down(hk, FN)
t.fire()
up(hk, FN)
check(True, "raising callbacks do not escape")

hk, ev, t = listener("vk:179", fn=False)
check(not hk.should_suppress(179, True), "keycode 179 is never swallowed, even as a saved shortcut")

check(globe_key_action() is None or isinstance(globe_key_action(), int), "globe_key_action never raises")

# ---- 7. macOS: real CGEvents through _handle_message ---------------------------------
if sys.platform == "darwin":
    print("--- macOS listener ---")
    import Quartz

    def cg(vk, is_down=True, flags=None, pid=0):
        e = Quartz.CGEventCreateKeyboardEvent(None, vk, is_down)
        if flags is not None:
            Quartz.CGEventSetType(e, Quartz.kCGEventFlagsChanged)
            Quartz.CGEventSetFlags(e, flags)
        # A created event carries OUR pid; hardware events carry 0.
        Quartz.CGEventSetIntegerValueField(e, Quartz.kCGEventSourceUnixProcessID, pid)
        return e

    def unstarted(hk):
        return hotkey._listener_class(keyboard, hk)(on_press=hk._on_press, on_release=hk._on_release)

    def send(lst, e):
        lst._handle_message(None, Quartz.CGEventGetType(e), e, None, False)

    hk, ev, t = listener()
    lst = unstarted(hk)
    send(lst, cg(63, flags=0x800000))
    check(ev == [] and t.made, "real flagsChanged 63 with 0x800000 = Fn down")
    send(lst, cg(63, flags=0))
    check(ev == ["start", "end"], "without 0x800000 = Fn up")
    ev.clear()
    send(lst, cg(63, flags=0x800000))
    t.fire()
    send(lst, cg(179, True))
    send(lst, cg(179, False))
    send(lst, cg(51, True))
    send(lst, cg(51, False))
    send(lst, cg(63, flags=0))
    check(ev == ["start", "cancel"], "real 179 ignored, real Delete cancels")

    ev.clear()
    made = len(t.made)
    send(lst, cg(63, flags=0x800000, pid=os.getpid()))
    send(lst, cg(63, flags=0, pid=os.getpid()))
    check(ev == [] and len(t.made) == made, "own-process Fn events are ignored")
    for e in (cg(63, flags=0x800000, pid=1), cg(63, flags=0, pid=1)):
        send(lst, e)
    check(ev == ["start", "end"], "events injected by another process count as real")

    enabled = []
    real_enable = Quartz.CGEventTapEnable
    Quartz.CGEventTapEnable = lambda tap, on: enabled.append((tap, on))
    lst._saghi_tap = "tap"
    for kind in (0xFFFFFFFE, 0xFFFFFFFF):
        lst._handle_message(None, kind, None, None, False)
    Quartz.CGEventTapEnable = real_enable
    check(enabled == [("tap", True)] * 2, "a disabled tap is enabled again")

    hk, ev, t = listener(fn=False)
    lst = unstarted(hk)
    send(lst, cg(59, flags=Quartz.kCGEventFlagMaskControl))
    send(lst, cg(55, flags=Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskCommand))
    send(lst, cg(63, flags=0x800000 | Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskCommand))
    check(ev == ["start"], "Fn off: an Fn press does not cancel a primary hold (as before)")
    send(lst, cg(55, flags=Quartz.kCGEventFlagMaskControl))
    check(ev == ["start", "end"], "Fn off: primary works through _handle_message")

    real_pid = hotkey._event_source_pid
    hotkey._event_source_pid = boom
    send(lst, cg(55, flags=Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskCommand))
    check(ev[-1] == "start", "a failing own-event check passes the event on")
    hotkey._event_source_pid = real_pid

    lst._saghi_handled = boom
    send(lst, cg(55, flags=Quartz.kCGEventFlagMaskControl))
    send(lst, cg(55, flags=Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskCommand))
    check(ev[-2:] == ["end", "start"], "a failing event filter falls back to pynput's own handling")

    # the two overrides start() runs, against a fake CGEventTapCreate and no run loop
    from pynput._util import darwin as pdarwin

    real_create = pdarwin.CGEventTapCreate
    taps: list = []
    sentinel = object()
    result = [sentinel]
    pdarwin.CGEventTapCreate = lambda *a: taps.append(a) or result[0]
    try:
        lst = unstarted(hk)
        check(lst._create_event_tap() is sentinel and lst._saghi_tap is sentinel, "the tap is kept for re-enabling")
        check(taps[-1][2] == Quartz.kCGEventTapOptionListenOnly, "no intercept: listen-only tap")
        active = hotkey._listener_class(keyboard, hk)(darwin_intercept=lambda t, e: e)
        active._create_event_tap()
        check(taps[-1][2] == Quartz.kCGEventTapOptionDefault, "with an intercept: active tap")
        result[0] = None
        lst = unstarted(hk)
        n = len(taps)
        lst._run()
        check(len(taps) == n + 1 and lst._saghi_tap is None, "_run goes through our override and returns")
    finally:
        pdarwin.CGEventTapCreate = real_create

    # the tap kind: capture what start() hands pynput, without starting anything
    real_class = hotkey._listener_class
    captured: list = []

    class Fake:
        def __init__(self, **kw):
            captured.append(kw)

        def start(self):
            pass

        def stop(self):
            captured.append("stopped")

        def join(self, timeout=None):
            pass

    hotkey._listener_class = lambda _kb, _owner=None: Fake
    try:
        hk, ev, t = listener(fn=False)
        hk.start()
        check("darwin_intercept" not in captured[-1], "modifier-only: no active tap")
        n = len(captured)
        hk.set_fn_enabled(True)
        check(len(captured) == n, "Fn on a modifier-only shortcut: no restart")
        hk.stop()

        hk, ev, t = listener("vk:10", fn=False)
        hk.start()
        intercept = captured[-1]["darwin_intercept"]
        own, other = cg(10, True, pid=os.getpid()), cg(10, True)
        check(intercept(10, own) is own, "the intercept passes our own events")
        check(intercept(10, other) is None, "... and drops the shortcut's key")
        intercept(11, other)
        hk.set_fn_enabled(True)
        check("darwin_intercept" not in captured[-1] and "stopped" in captured, "Fn on: restarted without the active tap")
        hk.set_fn_enabled(False)
        check("darwin_intercept" in captured[-1], "Fn off: the active tap is back")
        hk.stop()

        n = len(captured)
        hk, ev, t = listener("vk:10")  # Fn already on at start-up
        hk.start()
        check(len(captured) == n + 1 and "darwin_intercept" not in captured[-1], "started with Fn on: listen-only")
        hk.stop()
    finally:
        hotkey._listener_class = real_class

print(f"\nALL PASSED ({_checks} checks)")
