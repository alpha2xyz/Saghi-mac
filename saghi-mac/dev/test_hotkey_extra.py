#!/usr/bin/env python3
"""
The extra shortcuts: Fn as a second dictation shortcut, trigger shortcuts
(paste last), conflicts, own-process events and failure safety. Synthetic keys
and a fake timer; on macOS also real CGEvent objects through the listener's
_handle_message. No listener is ever started, so no event tap is created.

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
from saghi.hotkey import FnStateMachine, HotkeyListener, HotkeyStateMachine, TriggerMachine, globe_key_action
from saghi.hotkey_labels import hotkey_label
from saghi.hotkey_spec import is_safe_paste_hotkey, parse_hotkey, shortcuts_conflict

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
for name, stopper in (("stop", lambda h: h.stop()), ("pause", lambda h: h.set_paused(True)),
                      ("fn off", lambda h: h.set_fn_enabled(False))):
    hk, ev, t = listener()
    down(hk, FN)
    t.fire()
    stopper(hk)
    up(hk, FN)
    check(ev == ["start", "cancel"], f"{name} during an Fn hold: one cancel (got {ev})")
    hk, ev, t = listener()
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
    hk.set_extra("paste", "alt+vk:9", None)  # needs the active tap: the listener restarts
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

# ---- 3. two dictation shortcuts -------------------------------------------------
print("--- primary + Fn ---")
hk, ev, t = listener()
down(hk, Key.ctrl, Key.cmd)
check(ev == ["start"], "primary holding")
down(hk, FN)
up(hk, FN)
check(ev == ["start"] and not t.made, "Fn during a primary hold: no cancel, no second start")
up(hk, Key.cmd, Key.ctrl)
check(ev == ["start", "end"], "the holder's release ends it")

hk, ev, t = listener()
down(hk, FN)
t.fire()
down(hk, Key.ctrl, Key.cmd)
check(ev == ["start"], "primary's keys during an Fn hold: no cancel, no second start")
up(hk, Key.cmd, Key.ctrl)
check(ev == ["start"], "releasing them ends nothing")
up(hk, FN)
check(ev == ["start", "end"], "Fn's release ends it")

hk, ev, t = listener("vk:10")
down(hk, FN)
t.fire()
down(hk, SECTION)
check(ev == ["start"], "single-key primary during an Fn hold: ignored")
check(hk.should_suppress(10, True) and hk.should_suppress(10, False), "... and still does not type")
up(hk, SECTION, FN)
check(ev == ["start", "end"], "then Fn ends it")

hk, ev, t = listener()
down(hk, FN, Key.ctrl, Key.cmd)
check(ev == ["start"] and t.made[-1].cancelled, "primary inside Fn's 200 ms: that Fn press dies, primary starts")
up(hk, Key.cmd, Key.ctrl, FN)
check(ev == ["start", "end"], "... one start, one end")

# latched: nothing is held, the other shortcut stops it
hk, ev, t = listener()
down(hk, Key.ctrl, Key.cmd)
up(hk, Key.ctrl, Key.cmd)
ev.clear()
down(hk, FN)
up(hk, FN)
check(ev == ["start", "end"], "latched by primary, stopped with Fn")
down(hk, FN)
up(hk, FN)
ev.clear()
down(hk, Key.ctrl, Key.cmd)
up(hk, Key.ctrl, Key.cmd)
check(ev == ["start", "end"], "latched by Fn, stopped with primary")

hk, ev, t = listener()
down(hk, FN, Key.esc)
up(hk, Key.esc, FN)
check(ev == ["esc"], "on_escape only once (from the primary)")

# ---- 4. trigger shortcuts -------------------------------------------------------
print("--- extra shortcuts ---")


def with_extra(combo="alt+vk:9", primary="ctrl+cmd"):
    hk, ev, _t = listener(primary, fn=False)
    fired: list = []
    check(hk.set_extra("paste", combo, lambda: fired.append(1)), f"{combo} registered")
    # Synthetic keys are not physically down: no asking the real keyboard.
    hk._extras["paste"].key_state = None
    return hk, ev, fired


hk, ev, fired = with_extra()
down(hk, Key.alt, V)
check(fired == [] and hk.should_suppress(9, True) and hk.should_suppress(9, True), "Option+V down: swallowed, no trigger")
up(hk, V)
check(fired == [] and hk.should_suppress(9, False), "V up, Option still held: not yet")
up(hk, Key.alt)
check(fired == [1] and ev == [], "all keys up: one trigger, the primary is untouched")
down(hk, Key.alt_r, V)
up(hk, Key.alt_r)
check(fired == [1], "modifier up first: still waiting for V")
up(hk, V)
check(fired == [1, 1], "then it triggers")

for extra in (Key.shift, Key.cmd, Key.ctrl):
    hk, ev, fired = with_extra()
    down(hk, extra, Key.alt, V)
    swallowed = hk.should_suppress(9, True)
    up(hk, V, Key.alt, extra)
    check(fired == [] and not swallowed, f"extra {extra.name} held: no trigger, not swallowed")

hk, ev, fired = with_extra()
down(hk, Key.alt, V, A)
up(hk, A, V, Key.alt)
check(fired == [], "another key while down: no trigger")
down(hk, Key.alt, V)
up(hk, V)
down(hk, Key.shift)
up(hk, Key.shift, Key.alt)
check(fired == [], "a modifier joining before all are up: no trigger")
down(hk, V, Key.alt)
up(hk, V, Key.alt)
check(fired == [], "key before modifier: no trigger")
down(hk, Key.alt, V)
up(hk, V, Key.alt)
check(fired == [1], "the next clean press triggers")

hk, ev, fired = with_extra("alt+cmd")
down(hk, Key.cmd, Key.alt)
up(hk, Key.alt)
check(fired == [], "modifier pair: one still down")
up(hk, Key.cmd)
check(fired == [1] and not hk.needs_intercept, "modifier pair triggers when both are up; no intercept")
down(hk, Key.cmd, Key.alt, V)
up(hk, V, Key.alt, Key.cmd)
check(fired == [1], "modifier pair + a letter: no trigger")

hk, ev, fired = with_extra("vk:96")
down(hk, Key.f5)
up(hk, Key.f5)
down(hk, Key.cmd, Key.f5)
up(hk, Key.f5, Key.cmd)
check(fired == [1], "single key: exact too")

# a modifier release that got lost
hk, ev, fired = with_extra()
machine = hk._extras["paste"]
machine.key_state = lambda vk: vk == 58
down(hk, Key.cmd_l)  # never released
down(hk, Key.alt_l, V)
up(hk, V, Key.alt_l)
check(fired == [1], "a stale modifier is dropped when the keyboard says it is up")

# left Option released while right is down arrives as a PRESS: Option stays
# "held" after both are up, and a plain V must still type (press, then intercept)
hk, ev, fired = with_extra()
hk._extras["paste"].key_state = lambda vk: False  # nothing is physically down
tap = hotkey.make_intercept(hk, lambda vk: vk)
down(hk, Key.alt_l, Key.alt_r, Key.alt_l)
up(hk, Key.alt_r)
for attempt in ("first", "second"):
    down(hk, V)
    check(tap(10, 9) == 9, f"{attempt} plain V after a lost Option release: typed")
    up(hk, V)
    check(tap(11, 9) == 9 and fired == [], "... and nothing pasted")
hk._extras["paste"].key_state = lambda vk: vk == 58
down(hk, Key.alt_l, V)
check(tap(10, 9) is None, "a real Option+V is still swallowed")
up(hk, V)
check(tap(11, 9) is None, "... with its key-up")
up(hk, Key.alt_l)
check(fired == [1], "... and triggers")

hk, ev, fired = with_extra()
down(hk, Key.alt, V)
hk.stop()
up(hk, V, Key.alt)
check(fired == [], "stop forgets a half-done press")
down(hk, Key.alt, V)
hk.set_paused(True)
up(hk, V, Key.alt)
hk.set_paused(False)
check(fired == [], "pause forgets it too")
check(hk.set_extra("paste", None) and not hk.needs_intercept and not hk._extras, "None removes it")
check(not hk.set_extra("paste", "fn") and not hk.set_extra("paste", "junk") and not hk._extras, "invalid combos are refused")

# ---- 5. conflicts ----------------------------------------------------------------
print("--- conflicts ---")
for a, b, want in (
    ("alt+vk:9", "vk:9+alt", True), ("alt+vk:9", "cmd+vk:9", True), ("vk:10", "vk:10", True),
    ("alt", "alt+vk:9", True), ("alt+vk:9", "alt_r", True), ("ctrl+cmd", "cmd+vk:9", True),
    ("ctrl+cmd", "alt+vk:9", False), ("vk:10", "alt+vk:9", False), ("alt+vk:0", "alt+vk:9", False),
    ("ctrl+alt", "cmd+shift", False), ("alt_l", "alt_r", True), ("fn", "fn", True), ("fn", "alt", False),
    ("junk", "junk", False),
):
    check(shortcuts_conflict(a, b) is want and shortcuts_conflict(b, a) is want, f"conflict({a}, {b}) = {want}")

# ---- 5b. which shortcuts may be "paste last" --------------------------------------
print("--- paste-last rule ---")
from saghi import hotkey_spec  # noqa: E402

check(hotkey_spec._F_KEY_VKS == {hotkey._NAMED_KEY_VK[f"f{i}"] for i in range(1, 21)}, "the F-key codes are F1-F20")
names_of = {hotkey_label(f"vk:{vk}") for vk in hotkey_spec._COMMAND_RESERVED_VKS}
check(names_of == {*"ACVXZSQWNTPFO", "Space", "Tab"}, f"the reserved Command keys (got {sorted(names_of)})")
for combo in ("alt+vk:9", "ctrl+vk:9", "shift+vk:9", "cmd+vk:11", "alt+vk:49", "vk:122", "vk:90", "cmd+vk:96"):
    check(is_safe_paste_hotkey(combo), f"{combo} is allowed")
for combo in ("alt", "alt_r", "ctrl+cmd", "vk:9", "vk:49", "vk:48", "vk:36", "cmd+vk:9", "cmd_l+vk:0", "cmd_r+vk:12",
              "cmd+vk:49", "cmd+vk:48", "vk:9+cmd", "fn", "junk", None):
    check(not is_safe_paste_hotkey(combo), f"{combo} is refused")

# ---- 6. failures stay inside ------------------------------------------------------
print("--- exceptions ---")


def boom(*_a):
    raise RuntimeError("boom")


hk = HotkeyListener("ctrl+cmd", on_hold_started=boom, on_hold_ended=boom, timer_factory=(t := Timers()))
hk.set_fn_enabled(True)
fired = []
hk.set_extra("bad", "alt+vk:9", boom)
hk.set_extra("good", "alt+vk:9", lambda: fired.append(1))
for machine in hk._extras.values():
    machine.key_state = None  # synthetic keys are not physically down
down(hk, Key.ctrl, Key.cmd)
up(hk, Key.ctrl, Key.cmd)
down(hk, FN)
t.fire()
up(hk, FN)
down(hk, Key.alt, V)
up(hk, V, Key.alt)
check(fired == [1], "raising callbacks do not escape and do not stop the other shortcuts")
hk._extras["bad"].should_suppress = boom
down(hk, Key.alt)
down(hk, V)
check(hk.should_suppress(9, True), "a failing shortcut does not stop the others' suppression")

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
    fired = []
    hk.set_extra("paste", "alt+vk:9", lambda: fired.append(1))
    alt = Quartz.kCGEventFlagMaskAlternate
    hk._extras["paste"].key_state = None
    for e in (cg(58, flags=alt), cg(9, True), cg(9, False), cg(58, flags=0)):
        Quartz.CGEventSetIntegerValueField(e, Quartz.kCGEventSourceUnixProcessID, os.getpid())
        send(lst, e)
    check(fired == [], "own-process keys never trigger")
    for e in (cg(58, flags=alt), cg(9, True), cg(9, False), cg(58, flags=0)):
        send(lst, e)
    check(fired == [1], "the same keys from elsewhere trigger")
    injected = [cg(58, flags=alt, pid=1), cg(9, True, pid=1), cg(9, False, pid=1), cg(58, flags=0, pid=1)]
    for e in injected:
        send(lst, e)
    check(fired == [1, 1], "events injected by another process count as real")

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
        check("darwin_intercept" not in captured[-1], "modifier-only, nothing extra: no active tap")
        n = len(captured)
        hk.set_fn_enabled(True)
        hk.set_extra("paste", "alt+cmd", None)
        check(len(captured) == n, "adding Fn or a modifier-only extra: no restart, no active tap")
        hk.set_extra("paste", "alt+vk:9", None)
        check("darwin_intercept" in captured[-1] and "stopped" in captured, "a key extra restarts with the active tap")
        intercept = captured[-1]["darwin_intercept"]
        hk._on_press(Key.alt)
        other, own = cg(9, True), cg(9, True, pid=os.getpid())
        check(intercept(10, own) is own, "the intercept passes our own events")
        check(intercept(10, other) is None, "... and drops the extra's key")
        n = len(captured)
        hk.set_extra("paste", "cmd+vk:9", None)
        check(len(captured) == n, "same answer: no restart")
        hk.set_extra("paste", None)
        check("darwin_intercept" not in captured[-1], "removed: back to listen-only")
        hk.stop()
    finally:
        hotkey._listener_class = real_class

print(f"\nALL PASSED ({_checks} checks)")
