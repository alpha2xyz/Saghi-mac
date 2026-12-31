"""
Global press-and-HOLD hotkey detection. The shortcut is any 1 or 2 keys
(see `hotkey_spec.py` for the string format): a single key, two modifiers, or
a modifier plus a key. `COMBOS` below lists the original two-modifier presets,
kept as known-good examples.

Next to that primary shortcut the listener can carry two optional extras, both
off by default: Fn alone as a second dictation shortcut (`FnStateMachine`,
macOS only) and "trigger" shortcuts that act once on release (`TriggerMachine`).

Two pieces, deliberately separated:

  1. `HotkeyStateMachine` -- pure Python, ZERO pynput/Qt/thread dependency.
     Consumes normalized press/release events and decides when the whole
     combo transitions held/not-held, when Esc cancels a hold, and swallows
     macOS's key-repeat noise. This is what `dev/test_hotkey_logic.py`
     drives directly with synthetic `pynput.keyboard.Key` values -- no real
     listener, no real keyboard, fully deterministic.

  2. `HotkeyListener` -- the real thing: wraps `pynput.keyboard.Listener`
     and feeds its press/release callbacks into a `HotkeyStateMachine`.

Semantics (combo = 1 or 2 tokens, e.g. ("ctrl", "cmd") or ("alt", "vk:0")):

  - ALL keys of the combo down -> `hold_started` fires once. A modifier family
    ("ctrl") matches either side, a side-specific token ("alt_r") only that
    side. When the combo has an ordinary key, that key must go down LAST
    (so typing "a" and then touching Option never starts a dictation).
  - ANY one of them lifts -> `hold_ended` fires once (unless the hold was
    cancelled -- see below), and the state resets so a fresh press cycle
    can fire `hold_started` again.
  - `Esc` pressed while holding -> `cancelled` fires once, and the eventual
    release of the modifier keys is swallowed (no `hold_ended` for a
    cancelled hold). A repeated/auto-repeated Esc press during the same
    hold does NOT fire `cancelled` a second time.
  - Any other (non-combo, non-modifier) key pressed while holding cancels the same
    way as Esc: the user is typing a shortcut that shares our modifiers
    (Ctrl+Cmd+Space, Shift+Cmd+4, ...), not dictating.
  - `on_escape` fires on EVERY Esc press (held combo or not), once per
    physical press (key-repeat of a held Esc is swallowed). The controller
    uses it to discard a recording that is latched (tap-to-toggle) and so
    has no held combo. While holding, `cancelled` fires as well (same
    press); a consumer that treats both as "discard" is idempotent.
  - Debounce: macOS's own key-repeat re-fires `on_press` for a key that's
    already held (both plain keys and, per the task's explicit warning,
    can happen for modifiers too on some setups). Set-membership updates
    are naturally idempotent (adding an already-present element is a
    no-op), so this needs no separate repeat-suppression logic beyond the
    "did the required set membership actually change" checks already in
    `handle_press`/`handle_release`.

THREADING (see `HotkeyListener`'s docstring for detail): `pynput.keyboard
.Listener` invokes its callbacks on its own background thread, NOT the Qt
main thread. `HotkeyListener`'s `on_hold_started`/`on_hold_ended`/
`on_cancelled`/`on_escape` constructor callbacks therefore also run on that thread.
This module has zero Qt dependency by design (same convention as
recorder.py/settings.py/engine.py) -- the caller (`ui/dictation.py`'s
`DictationController`, a `QObject`) is responsible for marshaling these
calls onto the Qt main thread, which it does by having its callbacks do
nothing but `Signal.emit()` -- Qt's own signal/slot machinery auto-queues
delivery to whatever thread the connected slot's receiver object lives on
(the same pattern Phase 4's `FileJobWorker` QThread already relies on for
its `progress`/`finished_ok`/`failed` signals), so no manual lock/queue is
needed here.

The optional Fn shortcut adds one more thread: its 200 ms timer. The listener's
`_events_lock` is shared with that timer, so key events and the timer never run
the state machines at the same time, and "started" is always emitted before
"ended".
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from typing import Callable, Dict, FrozenSet, Optional, Tuple

from .hotkey_spec import (
    DEFAULT_HOTKEY,
    ESC_VK,
    FN_COMBO,
    FN_VK,
    GLOBE_VK,
    MODIFIER_VK_TO_TOKEN,
    family_of,
    parse_hotkey,
    vk_of,
    vk_token,
)

logger = logging.getLogger("saghi.hotkey")

# The original two-modifier presets, kept as known-good examples. Any valid
# shortcut string (hotkey_spec.parse_hotkey) works, not only these.
COMBOS: Dict[str, FrozenSet[str]] = {
    "ctrl+cmd": frozenset({"ctrl", "cmd"}),
    "alt+cmd": frozenset({"alt", "cmd"}),
    "shift+cmd": frozenset({"shift", "cmd"}),
    "ctrl+alt": frozenset({"ctrl", "alt"}),
    "ctrl+shift": frozenset({"ctrl", "shift"}),
}

DEFAULT_COMBO = DEFAULT_HOTKEY

# CGEventType values of a key going down / up (Quartz kCGEventKeyDown/Up).
_KEY_DOWN = 10
_KEY_UP = 11
_FLAGS_CHANGED = 12
# kCGEventTapDisabledByTimeout / ...ByUserInput: macOS switched our tap off.
_TAP_DISABLED = (0xFFFFFFFE, 0xFFFFFFFF)
_FLAG_FN = 0x800000  # kCGEventFlagMaskSecondaryFn
_FLAGS_MODIFIERS = 0x1E0000  # shift | control | option | command

# Fn must be held alone this long before a press-and-hold dictation starts.
FN_HOLD_DELAY_S = 0.2

_logged: set = set()


def _log_once(where: str) -> None:
    """Call from an `except` block: log that failure the first time only."""
    if where not in _logged:
        _logged.add(where)
        logger.warning("Hotkey: %s failed (logged once)", where, exc_info=True)


def globe_key_action() -> Optional[int]:
    """
    macOS "Press Globe key to:" (AppleFnUsageType in com.apple.HIToolbox):
    0 = do nothing; None = never set (or not readable, or not a Mac). Read only.
    """
    if sys.platform != "darwin":
        return None
    try:
        from CoreFoundation import CFPreferencesAppSynchronize, CFPreferencesCopyAppValue

        CFPreferencesAppSynchronize("com.apple.HIToolbox")  # see a change made while we run
        value = CFPreferencesCopyAppValue("AppleFnUsageType", "com.apple.HIToolbox")
        return None if value is None else int(value)
    except Exception:  # noqa: BLE001
        _log_once("reading the Globe key setting")
        return None


def _thread_timer(delay: float, fn: Callable[[], None]):
    timer = threading.Timer(delay, fn)
    timer.daemon = True
    return timer


# macOS virtual key codes of pynput's named keys, looked up by NAME so the
# mapping is the same on every platform (on Linux, Key.<name>.value.vk is an
# X keysym, not a macOS code; on macOS these equal pynput's own values).
_NAMED_KEY_VK: Dict[str, int] = {
    "ctrl": 59, "ctrl_l": 59, "ctrl_r": 62,
    "alt": 58, "alt_l": 58, "alt_r": 61, "alt_gr": 61,
    "cmd": 55, "cmd_l": 55, "cmd_r": 54,
    "shift": 56, "shift_l": 56, "shift_r": 60,
    "esc": 53, "space": 49, "tab": 48, "enter": 36, "backspace": 51, "delete": 117,
    "caps_lock": 57, "up": 126, "down": 125, "left": 123, "right": 124,
    "home": 115, "end": 119, "page_up": 116, "page_down": 121,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100,
    "f9": 101, "f10": 109, "f11": 103, "f12": 111, "f13": 105, "f14": 107, "f15": 113,
    "f16": 106, "f17": 64, "f18": 79, "f19": 80, "f20": 90,
}


def _vk_of_key(key) -> Optional[int]:
    """The macOS virtual key code of a pynput key: named keys by name, others by KeyCode.vk."""
    name = getattr(key, "name", None)
    if isinstance(name, str) and name in _NAMED_KEY_VK:
        return _NAMED_KEY_VK[name]
    vk = getattr(key, "vk", None)
    if vk is None:
        vk = getattr(getattr(key, "value", None), "vk", None)
    return vk if isinstance(vk, int) else None


class HotkeyStateMachine:
    """
    Pure combo-hold state machine -- see module docstring for the full
    semantics. Feed it pynput keys via `handle_press()`/`handle_release()`;
    it calls the optional callbacks synchronously, on whatever thread called
    handle_press/handle_release. Keys are identified by virtual key code, so
    this class needs no pynput import.

    `HotkeyStateMachine("fn", ...)` builds an `FnStateMachine`.
    """

    # While this returns True no new hold starts (the other dictation shortcut
    # is holding). Set by HotkeyListener.
    blocked: Optional[Callable[[], bool]] = None

    def __new__(cls, combo: str = DEFAULT_COMBO, *args, **kwargs):
        if cls is HotkeyStateMachine and combo == FN_COMBO:
            cls = FnStateMachine
        return object.__new__(cls)

    def __init__(
        self,
        combo: str = DEFAULT_COMBO,
        on_hold_started: Optional[Callable[[], None]] = None,
        on_hold_ended: Optional[Callable[[], None]] = None,
        on_cancelled: Optional[Callable[[], None]] = None,
        on_escape: Optional[Callable[[], None]] = None,
    ) -> None:
        self.on_hold_started = on_hold_started
        self.on_hold_ended = on_hold_ended
        self.on_cancelled = on_cancelled
        self.on_escape = on_escape
        self._esc_down = False
        self._held: set = set()  # side-specific modifier tokens + "vk:<n>" tokens
        self._swallowed: set = set()  # vks whose key-down we dropped (see should_suppress)
        self._holding = False
        self._cancelled_this_hold = False
        self._paused = False
        self._required: Tuple[str, ...] = ()
        self._key_token: Optional[str] = None
        self._key_vk: Optional[int] = None
        self.set_combo(combo)

    def set_combo(self, combo: str) -> None:
        tokens = parse_hotkey(combo)
        if tokens is None:
            raise ValueError(f"Invalid hotkey combo: {combo!r}")
        self._combo_name = "+".join(tokens)
        self._required = tokens
        self._key_token = next((t for t in tokens if family_of(t) is None), None)
        self._key_vk = vk_of(self._key_token) if self._key_token else None
        # Changing the combo mid-hold would leave stale state; the
        # documented call pattern (ui/dictation.py) only calls set_combo()
        # when no hold is in progress, but reset defensively regardless.
        #
        # NOT LOCKED against a concurrent handle_press()/handle_release()
        # call from the pynput listener thread -- ui/dictation.py's
        # DictationController._on_settings_changed() calls this on the Qt
        # main thread while handle_press/handle_release run on the listener
        # thread. CPython's GIL makes each attribute assignment/set mutation
        # atomic, so the worst realistic outcome is one spurious (or missed)
        # `hold_ended` right at the moment the combo is changed, which
        # DictationController's own `_busy`/`_recording_active` guards
        # absorb. Changing the shortcut needs the Settings page, which is
        # not the moment the shortcut is being held. `_swallowed` is kept on
        # purpose so the key-up of a key whose down we dropped is dropped too.
        self._held.clear()
        self._holding = False
        self._cancelled_this_hold = False
        self._esc_down = False

    @property
    def combo(self) -> str:
        return self._combo_name

    @property
    def is_holding(self) -> bool:
        return self._holding

    def set_paused(self, paused: bool) -> None:
        """
        While paused every event is ignored (no callbacks, nothing suppressed).
        The settings page pauses the shortcut while it records a new one.
        """
        self._paused = bool(paused)
        self.reset()

    def reset(self) -> None:
        """Forget what is held, silently."""
        self._held.clear()
        self._holding = False
        self._cancelled_this_hold = False
        self._esc_down = False

    @property
    def needs_intercept(self) -> bool:
        """True when the combo has an ordinary key whose events must be dropped."""
        return self._key_token is not None

    def _modifier_down(self, token: str) -> bool:
        fam = family_of(token)
        if token == fam:
            return f"{fam}_l" in self._held or f"{fam}_r" in self._held
        return token in self._held

    def _satisfied(self) -> bool:
        return all(self._modifier_down(t) if family_of(t) else t in self._held for t in self._required)

    def _modifiers_down(self) -> bool:
        """Every modifier of the combo is down (vacuously true for a single key)."""
        return all(self._modifier_down(t) for t in self._required if family_of(t))

    def should_suppress(self, vk: int, is_down: bool) -> bool:
        """
        Should this key event be dropped before it reaches the focused app?
        Only the combo's ordinary key (if it has one) is ever dropped, and only
        while the rest of the combo (its modifier, if any) is down. A dropped
        key-down is remembered so its key-repeats and its key-up are dropped
        too, even if the modifier was released first. Never Esc; modifier-only
        combos drop nothing.
        """
        if vk == ESC_VK or self._paused:
            return False
        if self._key_vk is None or vk != self._key_vk:
            self._swallowed.discard(vk)
            return False
        if is_down:
            if vk in self._swallowed:
                return True  # key-repeat of a key we are swallowing
            if self._modifiers_down():
                self._swallowed.add(vk)
                return True
            return False
        if vk in self._swallowed:
            self._swallowed.discard(vk)
            return True
        return False

    def _cancel_hold(self, why: str) -> None:
        if self._holding and not self._cancelled_this_hold:
            self._cancelled_this_hold = True
            # is_holding drops to False immediately -- a cancelled hold is
            # over as far as callers are concerned, even though the physical
            # keys may still be down. That makes the later release a no-op.
            self._holding = False
            logger.debug("Hotkey hold cancelled: %s", why)
            if self.on_cancelled:
                self.on_cancelled()

    @staticmethod
    def _token_of(key) -> Tuple[Optional[str], bool]:
        """(token, is_modifier). token None = a key we cannot identify."""
        vk = _vk_of_key(key)
        if vk is None:
            return None, False
        mod = MODIFIER_VK_TO_TOKEN.get(vk)
        if mod is not None:
            return mod, True
        return vk_token(vk), False

    def handle_press(self, key) -> None:
        if self._paused:
            return
        if _vk_of_key(key) == ESC_VK:
            if self._esc_down:
                return  # key-repeat of an Esc that is still down
            self._esc_down = True
            self._cancel_hold("Esc")
            if self.on_escape:
                self.on_escape()
            return

        token, is_mod = self._token_of(key)
        if token is None or (not is_mod and token not in self._required):
            # Any other key pressed while the combo is held means the user
            # is typing a keyboard shortcut that happens to share our
            # modifiers (Ctrl+Cmd+Space opens the emoji picker, Shift+Cmd+4
            # takes a screenshot, ...), not dictating -- cancel the hold
            # exactly like Esc does, so no stray recording gets transcribed.
            self._cancel_hold("another key was pressed")
            return

        was_all_present = self._satisfied()
        self._held.add(token)
        now_all_present = self._satisfied()

        if now_all_present and not was_all_present and not self._holding:
            # With an ordinary key in the combo it must be the LAST one down.
            if self._key_token is not None and token != self._key_token:
                return
            if self.blocked is not None and self.blocked():
                return
            self._holding = True
            self._cancelled_this_hold = False
            logger.debug("Hotkey combo %s: hold started", self._combo_name)
            if self.on_hold_started:
                self.on_hold_started()

    def handle_release(self, key) -> None:
        if self._paused:
            return
        if _vk_of_key(key) == ESC_VK:
            self._esc_down = False
            return  # swallow Esc's own release -- see module docstring

        token, _is_mod = self._token_of(key)
        if token is None:
            return

        self._held.discard(token)

        # If this hold was cancelled, self._holding is already False (set
        # at cancel time) -- so this block is skipped, which IS the "swallow
        # the subsequent release" behaviour: no hold_ended for a cancelled hold.
        if self._holding and not self._satisfied():
            self._holding = False
            logger.debug("Hotkey combo %s: hold ended", self._combo_name)
            if self.on_hold_ended:
                self.on_hold_ended()


class FnStateMachine(HotkeyStateMachine):
    """
    Fn alone as a dictation shortcut. Nothing is emitted on key-down:

      - still held alone after 200 ms -> hold_started; release -> hold_ended;
      - released sooner, nothing else touched -> hold_started then hold_ended
        at once (the controller reads that as a tap);
      - another key first -> this press emits nothing at all (Fn+Delete,
        Fn+arrows); another key after the start -> cancelled.

    Feed it every key (Fn is vk 63). It never suppresses anything.
    """

    def __init__(
        self,
        combo: str = FN_COMBO,
        on_hold_started: Optional[Callable[[], None]] = None,
        on_hold_ended: Optional[Callable[[], None]] = None,
        on_cancelled: Optional[Callable[[], None]] = None,
        on_escape: Optional[Callable[[], None]] = None,
        timer_factory: Optional[Callable] = None,
        lock=None,
    ) -> None:
        self._timer_factory = timer_factory or _thread_timer
        self._lock = lock if lock is not None else threading.RLock()
        self._timer = None
        self._generation = 0
        self._down = False  # Fn is physically down
        self._dead = False  # ... and this press must do nothing (more)
        self._others: set = set()  # vks of the other keys that are down
        # True for a key of the other dictation shortcut (ignored while we hold).
        self.peer_owns: Optional[Callable[[int], bool]] = None
        super().__init__(combo, on_hold_started, on_hold_ended, on_cancelled, on_escape)

    def set_combo(self, combo: str) -> None:
        if combo != FN_COMBO:
            raise ValueError(f"Invalid hotkey combo: {combo!r}")
        self._combo_name = FN_COMBO
        self.reset()

    @property
    def needs_intercept(self) -> bool:
        return False

    def should_suppress(self, vk: int, is_down: bool) -> bool:
        return False

    def reset(self) -> None:
        with self._lock:
            self._cancel_timer()
            self._down = False
            self._dead = False
            self._holding = False
            self._others.clear()

    def forget_released(self, is_down: Callable[[int], bool]) -> None:
        """Drop keys whose release never reached us (`is_down(vk)`: physical state)."""
        with self._lock:
            self._others = {vk for vk in self._others if is_down(vk)}

    def _cancel_timer(self) -> None:
        # The generation makes a timer that already fired (and waits on the
        # lock) do nothing.
        self._generation += 1
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _is_blocked(self) -> bool:
        return self.blocked is not None and bool(self.blocked())

    def _start(self) -> None:
        if self.on_hold_started:
            self.on_hold_started()

    def _on_timer(self, generation: int) -> None:
        try:
            with self._lock:
                if generation != self._generation or not self._down or self._dead or self._paused:
                    return
                self._timer = None
                if self._is_blocked():
                    self._dead = True
                    return
                self._holding = True
                logger.debug("Fn: hold started")
                self._start()
        except Exception:  # noqa: BLE001
            _log_once("the Fn timer")

    def handle_press(self, key) -> None:
        with self._lock:
            if self._paused:
                return
            vk = _vk_of_key(key)
            if vk == GLOBE_VK:
                return
            if vk == FN_VK:
                if self._down:
                    return
                self._down = True
                self._dead = bool(self._others) or self._is_blocked()
                if not self._dead:
                    self._cancel_timer()
                    generation = self._generation
                    self._timer = self._timer_factory(FN_HOLD_DELAY_S, lambda: self._on_timer(generation))
                    self._timer.start()
                return
            if vk is not None and vk != ESC_VK:
                self._others.add(vk)
            if not self._down or self._dead:
                return
            if self._holding:
                if vk is not None and vk != ESC_VK and self.peer_owns is not None and self.peer_owns(vk):
                    return
                self._dead = True
                self._holding = False
                logger.debug("Fn: hold cancelled")
                if self.on_cancelled:
                    self.on_cancelled()
            else:
                self._dead = True
                self._cancel_timer()

    def handle_release(self, key) -> None:
        with self._lock:
            if self._paused:
                return
            vk = _vk_of_key(key)
            if vk != FN_VK:
                self._others.discard(vk)
                return
            if not self._down:
                return
            self._down = False
            self._cancel_timer()
            if self._holding:
                self._holding = False
                logger.debug("Fn: hold ended")
            elif not self._dead and not self._is_blocked():
                logger.debug("Fn: tap")
                self._start()
            else:
                return
            if self.on_hold_ended:
                self.on_hold_ended()


class TriggerMachine(HotkeyStateMachine):
    """
    An extra shortcut that acts once, on release (paste the last dictation).

    The modifiers must match EXACTLY (any extra one = no trigger, nothing
    suppressed). `on_trigger` fires when every key of the combo is up again,
    and not at all if any other key was pressed after the combo was complete.
    """

    def __init__(self, combo: str, on_trigger: Optional[Callable[[], None]] = None) -> None:
        self.on_trigger = on_trigger
        self._armed = False
        self._spoiled = False
        # vk -> physically down? Set by HotkeyListener to drop stale modifiers.
        self.key_state: Optional[Callable[[int], bool]] = None
        super().__init__(combo)

    def set_combo(self, combo: str) -> None:
        super().set_combo(combo)
        self.reset()

    def reset(self) -> None:
        super().reset()
        self._armed = False
        self._spoiled = False

    def _held_modifiers(self) -> list:
        return [t for t in self._held if family_of(t)]

    def _modifiers_down(self) -> bool:
        """Exactly the combo's modifiers are down (used by should_suppress too)."""
        required = [t for t in self._required if family_of(t)]
        return len(self._held_modifiers()) == len(required) and all(self._modifier_down(t) for t in required)

    def _combo_key_down(self) -> bool:
        return any(self._modifier_down(t) if family_of(t) else t in self._held for t in self._required)

    def _forget_released_modifiers(self, pressed: str) -> None:
        # A release can go missing (pynput reports the release of left Cmd
        # while right Cmd is down as a press), which would block the exact
        # match for good. The key just pressed is never questioned.
        if self.key_state is None:
            return
        for vk, token in MODIFIER_VK_TO_TOKEN.items():
            if token != pressed and token in self._held and not self.key_state(vk):
                self._held.discard(token)

    def handle_press(self, key) -> None:
        if self._paused:
            return
        vk = _vk_of_key(key)
        if vk == GLOBE_VK:
            return
        token, is_mod = (None, False) if vk == ESC_VK else self._token_of(key)
        own = token is not None and any(t == token or t == family_of(token) for t in self._required)
        if token is not None and (is_mod or own):
            self._held.add(token)
        if not own:
            if self._armed:
                self._spoiled = True
            return
        self._forget_released_modifiers(token)
        if self._armed:
            if is_mod and not self._modifiers_down():
                self._spoiled = True  # e.g. the other Option key joined
            return
        # With an ordinary key in the combo it must be the LAST one down.
        if self._key_token is not None and token != self._key_token:
            return
        if self._modifiers_down():
            self._armed = True
            self._spoiled = False

    def handle_release(self, key) -> None:
        if self._paused or _vk_of_key(key) == ESC_VK:
            return
        token, _is_mod = self._token_of(key)
        if token is None:
            return
        self._held.discard(token)
        if self._armed and not self._combo_key_down():
            self._armed = False
            if not self._spoiled and self.on_trigger:
                logger.debug("Shortcut %s: triggered", self._combo_name)
                self.on_trigger()


def make_intercept(state: HotkeyStateMachine, get_vk: Callable[[object], int]):
    """
    The `darwin_intercept` callback for pynput's Listener: `(event_type, event)`
    -> the event (pass it on) or None (drop it system wide). Tiny and
    exception-safe: any problem passes the event through. `get_vk` reads the
    virtual key code out of a CGEvent (injected so tests need no Quartz).
    """

    def _intercept(event_type, event):
        try:
            if event_type == _KEY_DOWN:
                is_down = True
            elif event_type == _KEY_UP:
                is_down = False
            else:
                return event
            if state.should_suppress(int(get_vk(event)), is_down):
                return None
        except Exception:  # noqa: BLE001 -- never break the user's typing
            pass
        return event

    return _intercept


def _event_source_pid(event) -> int:
    from Quartz import CGEventGetIntegerValueField, kCGEventSourceUnixProcessID

    return CGEventGetIntegerValueField(event, kCGEventSourceUnixProcessID)


def _is_own_event(event) -> bool:
    """Posted by this process (our own synthetic Cmd+V): never a shortcut."""
    try:
        return _event_source_pid(event) == os.getpid()
    except Exception:  # noqa: BLE001
        _log_once("reading the event's source process")
        return False


def _key_is_down(vk: int) -> bool:
    from Quartz import CGEventSourceKeyState, kCGEventSourceStateCombinedSessionState

    return bool(CGEventSourceKeyState(kCGEventSourceStateCombinedSessionState, vk))


def _listener_class(keyboard, owner=None):
    """
    pynput's Listener, except on macOS:

      - its thread reads the keyboard layout (TISCopyCurrentKeyboardInputSource
        / TSMGetInputSourceProperty) when it starts, and recent macOS kills the
        app (SIGTRAP in dispatch_assert_queue) when that runs off the main
        thread. Seen when the owner picked the key left of 1 (vk:10): the
        listener restarted from set_combo and Saghi quit. So read the layout
        here, on the caller's (main) thread, and hand the listener that value.
      - `_handle_message` additionally (with an `owner` HotkeyListener): turns
        the tap back on when macOS disables it, ignores events this process
        posted, and reports Fn (which pynput always reports as a release).
    """
    if sys.platform != "darwin":
        return keyboard.Listener
    context = None
    try:
        from pynput._util.darwin import keycode_context

        with keycode_context() as ctx:
            context = ctx
    except Exception:  # noqa: BLE001
        logger.warning("Could not read the keyboard layout on the main thread", exc_info=True)

    base = keyboard.Listener

    class _SaghiListener(base):
        _saghi_tap = None

        def _run(self):
            if context is None:
                super()._run()
                return
            self._context = context
            try:
                super(base, self)._run()  # skip base._run's off-thread layout read
            finally:
                self._context = None

        def _create_event_tap(self):
            self._saghi_tap = super()._create_event_tap()
            return self._saghi_tap

        def _handle_message(self, proxy, event_type, event, refcon, injected=False):
            if owner is not None:
                try:
                    if self._saghi_handled(event_type, event, injected):
                        return
                except Exception:  # noqa: BLE001 -- the listener must survive
                    _log_once("the keyboard event filter")
            super()._handle_message(proxy, event_type, event, refcon, injected)

        def _saghi_handled(self, event_type, event, injected) -> bool:
            """True when pynput must not see this event."""
            if (event_type & 0xFFFFFFFF) in _TAP_DISABLED:
                if self._saghi_tap is not None:
                    from Quartz import CGEventTapEnable

                    CGEventTapEnable(self._saghi_tap, True)
                logger.warning("macOS disabled the keyboard tap (%#x): enabled it again", event_type & 0xFFFFFFFF)
                return True
            if _is_own_event(event):
                return True
            if event_type == _FLAGS_CHANGED and owner.fn_enabled:
                from Quartz import CGEventGetFlags, CGEventGetIntegerValueField, kCGKeyboardEventKeycode

                if CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode) == FN_VK:
                    flags = CGEventGetFlags(event)
                    if flags & _FLAG_FN:
                        owner._forget_released(bool(flags & _FLAGS_MODIFIERS))
                        self.on_press(keyboard.KeyCode.from_vk(FN_VK), injected)
                    else:
                        self.on_release(keyboard.KeyCode.from_vk(FN_VK), injected)
                    return True
            return False

    return _SaghiListener


class HotkeyListener:
    """
    Real global-hotkey listener: `pynput.keyboard.Listener` feeding a
    `HotkeyStateMachine`. `start()`/`stop()` are idempotent-safe (calling
    either twice is a no-op the second time).

    The `darwin_intercept` option (which turns pynput's event tap from
    listen-only into an active one) is passed ONLY when the combo has an
    ordinary key to drop, so modifier-only shortcuts keep the lighter
    listen-only tap. If the combo changes between the two kinds while
    running, the listener restarts.

    Extras, off by default: `set_fn_enabled` (Fn alone as a second dictation
    shortcut, same three hold callbacks) and `set_extra` (trigger shortcuts).
    With neither in use this behaves as a single-shortcut listener. Like
    `set_combo`, both must be called on the main thread (they may restart the
    listener, which reads the keyboard layout).

    THREADING: all callbacks are invoked on pynput's own listener thread (Fn's
    "started" may also come from its timer thread) -- see module docstring.
    Callers that need to touch Qt/GUI state must marshal via a Qt signal, not
    call directly into widget code from these callbacks.
    """

    def __init__(
        self,
        combo: str = DEFAULT_COMBO,
        on_hold_started: Optional[Callable[[], None]] = None,
        on_hold_ended: Optional[Callable[[], None]] = None,
        on_cancelled: Optional[Callable[[], None]] = None,
        on_escape: Optional[Callable[[], None]] = None,
        timer_factory: Optional[Callable] = None,
    ) -> None:
        if parse_hotkey(combo) is None:  # also keeps "fn" out of the primary
            raise ValueError(f"Invalid hotkey combo: {combo!r}")
        self._events_lock = threading.RLock()
        self._timer_factory = timer_factory
        self._paused = False
        self._fn: Optional[FnStateMachine] = None
        self._extras: Dict[str, TriggerMachine] = {}  # replaced, never mutated
        self._state = HotkeyStateMachine(
            combo=combo,
            on_hold_started=on_hold_started,
            on_hold_ended=on_hold_ended,
            on_cancelled=on_cancelled,
            on_escape=on_escape,
        )
        self._listener = None
        self._with_intercept = False
        self._lock = threading.Lock()

    @property
    def combo(self) -> str:
        return self._state.combo

    def set_combo(self, combo: str) -> None:
        """Change the hotkey combo. Safe to call whether or not the listener is running."""
        self._state.set_combo(combo)
        self._restart_if_needed()

    @property
    def fn_enabled(self) -> bool:
        return self._fn is not None

    def set_fn_enabled(self, enabled: bool) -> None:
        """Fn alone as a second dictation shortcut (macOS only). Never needs the active tap."""
        try:
            with self._events_lock:
                if bool(enabled) == self.fn_enabled:
                    return
                if not enabled:
                    self._abort_fn()
                    self._fn = None
                    self._state.blocked = None
                    return
                fn = FnStateMachine(
                    on_hold_started=self._state.on_hold_started,
                    on_hold_ended=self._state.on_hold_ended,
                    on_cancelled=self._state.on_cancelled,
                    timer_factory=self._timer_factory,
                    lock=self._events_lock,
                )
                fn.set_paused(self._paused)
                fn.blocked = lambda: self._state.is_holding
                fn.peer_owns = self._primary_owns
                self._state.blocked = lambda: fn.is_holding
                self._fn = fn
        except Exception:  # noqa: BLE001
            _log_once("switching the Fn shortcut")

    def set_extra(self, name: str, combo: Optional[str], on_trigger: Optional[Callable[[], None]] = None) -> bool:
        """
        Add, replace or (combo None) remove the trigger shortcut `name`.
        False, and `name` left unregistered, when the combo is not valid.
        """
        try:
            machine = None
            if combo is not None and parse_hotkey(combo) is not None:
                machine = TriggerMachine(combo, on_trigger)
                machine.set_paused(self._paused)
                if sys.platform == "darwin":
                    machine.key_state = _key_is_down
            with self._events_lock:
                extras = {k: v for k, v in self._extras.items() if k != name}
                if machine is not None:
                    extras[name] = machine
                self._extras = extras
            self._restart_if_needed()
            if combo is not None and machine is None:
                logger.warning("Ignoring the invalid shortcut %r for %s", combo, name)
                return False
            return True
        except Exception:  # noqa: BLE001
            _log_once("registering an extra shortcut")
            return False

    def set_paused(self, paused: bool) -> None:
        """Ignore every shortcut while True (used while the settings page records a new one)."""
        with self._events_lock:
            self._paused = bool(paused)
            if paused:
                self._abort_fn()
            for machine in self._machines():
                machine.set_paused(paused)

    def _abort_fn(self) -> None:
        """
        Reset the Fn machine and, if that throws away a hold, report it as
        cancelled: its release will be ignored, so nothing else would end the
        recording. Call with _events_lock held.
        """
        fn = self._fn
        if fn is None:
            return
        held = fn.is_holding
        fn.reset()
        if held and fn.on_cancelled:
            try:
                fn.on_cancelled()
            except Exception:  # noqa: BLE001
                _log_once("cancelling an Fn hold")

    def _machines(self) -> list:
        fn = [self._fn] if self._fn is not None else []
        return [self._state, *fn, *self._extras.values()]

    def _primary_owns(self, vk: int) -> bool:
        token = MODIFIER_VK_TO_TOKEN.get(vk) or vk_token(vk)
        return any(t == token or t == family_of(token) for t in self._state._required)

    def _forget_released(self, any_modifier_down: bool) -> None:
        """Fn is going down: it must not be blocked by a release that got lost."""
        try:
            with self._events_lock:
                if self._fn is not None:
                    self._fn.forget_released(
                        lambda vk: (any_modifier_down or vk not in MODIFIER_VK_TO_TOKEN) and _key_is_down(vk)
                    )
        except Exception:  # noqa: BLE001
            _log_once("checking which keys are still down")

    def _on_press(self, key) -> None:
        self._dispatch(key, True)

    def _on_release(self, key) -> None:
        self._dispatch(key, False)

    def _dispatch(self, key, is_down: bool) -> None:
        """One key event to every shortcut; one failing never stops the others."""
        try:
            vk = _vk_of_key(key)
            if vk == GLOBE_VK:
                return
            with self._events_lock:
                for machine in self._machines():
                    # With Fn on, Fn is not "another key" for the primary.
                    if machine is self._state and vk == FN_VK and self._fn is not None:
                        continue
                    try:
                        (machine.handle_press if is_down else machine.handle_release)(key)
                    except Exception:  # noqa: BLE001
                        _log_once(f"the {machine.combo} shortcut")
        except Exception:  # noqa: BLE001
            _log_once("dispatching a key event")

    @property
    def needs_intercept(self) -> bool:
        return self._state.needs_intercept or any(m.needs_intercept for m in self._extras.values())

    def should_suppress(self, vk: int, is_down: bool) -> bool:
        """Drop this key event? Every shortcut is asked (each tracks what it swallowed)."""
        if vk == GLOBE_VK:
            return False
        answers = []
        for machine in [self._state, *self._extras.values()]:
            try:
                answers.append(machine.should_suppress(vk, is_down))
            except Exception:  # noqa: BLE001
                _log_once("suppressing a shortcut key")
        return any(answers)

    def _restart_if_needed(self) -> None:
        with self._lock:
            restart = self._listener is not None and self._with_intercept != self.needs_intercept
        if restart:
            self.stop()
            self.start()

    def start(self) -> None:
        from pynput import keyboard

        with self._lock:
            if self._listener is not None:
                return
            kwargs = {}
            self._with_intercept = self.needs_intercept
            if self._with_intercept:
                try:
                    from Quartz import CGEventGetIntegerValueField, kCGKeyboardEventKeycode

                    intercept = make_intercept(self, lambda ev: CGEventGetIntegerValueField(ev, kCGKeyboardEventKeycode))
                    kwargs["darwin_intercept"] = lambda t, ev: ev if _is_own_event(ev) else intercept(t, ev)
                except Exception:  # noqa: BLE001
                    # Without Quartz the key still works as a shortcut, it just
                    # also reaches the focused app.
                    logger.warning("Quartz unavailable: the shortcut key will not be suppressed")
                    self._with_intercept = False
            listener = _listener_class(keyboard, self)(
                on_press=self._on_press,
                on_release=self._on_release,
                **kwargs,
            )
            listener.start()
            self._listener = listener
            logger.info("Hotkey listener started (combo=%s)", self._state.combo)

    def _reset_extras(self) -> None:
        """Fn's timer dies with the listener; a half-pressed extra is forgotten."""
        with self._events_lock:
            self._abort_fn()
            for machine in self._extras.values():
                machine.reset()

    def stop(self) -> None:
        self._reset_extras()
        with self._lock:
            listener = self._listener
            self._listener = None
        if listener is not None:
            listener.stop()
            listener.join(timeout=2.0)
            logger.info("Hotkey listener stopped")
        self._reset_extras()  # an event may have arrived while it was stopping

    @property
    def is_running(self) -> bool:
        return self._listener is not None
