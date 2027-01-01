"""
`DictationController` -- owns the whole live-dictation flow end to end:

    hotkey hold_started -> start Recorder -> show indicator (recording)
    hotkey hold_ended    -> stop Recorder -> indicator (processing)
                            -> engine.transcribe_array() on a worker thread
                            -> cleanup (already applied inside
                               transcribe_array, per engine.py)
                            -> optional OpenRouter rephrase (Phase 6, same
                               worker thread, README_AR.md's «مساعد
                               OpenRouter الاختياري»; never blocks on
                               failure -- see _TranscribeWorker) -> paste.py
                               (clipboard + optional autopaste) -> save to
                               history (source="dictation") -> optionally
                               save the raw recording -> hide indicator
    hotkey cancelled / Esc -> stop+discard Recorder, indicator.show_discarded()

Optional features (all off by default, applied live, see _apply_features):
Fn as the dictation key in place of the saved shortcut, muting other audio
while recording (system_mute.py), and the bar's cancel / confirm buttons.

With `tap_to_toggle` (default) a tap (< TAP_MAX_S) latches the recording: it
goes on until the hotkey is pressed again; a longer hold stops on release.
Esc discards a held or latched recording at any time.

This is the Phase 5 counterpart to `filejob_page.py`'s `FileJobPage` +
`FileJobWorker` (Phase 4) -- same shape: real work happens on a background
`QThread`, never the UI thread; the shared `SaghiEngine` instance (see
ui/app.py's module docstring on why there is exactly one) is reused, never
constructed here.

THREADING: `saghi.hotkey.HotkeyListener`'s three callbacks run on pynput's
own listener thread, not the Qt main thread (see hotkey.py's module
docstring). `DictationController` marshals them onto the main thread the
same way Qt always does this: the callbacks passed to `HotkeyListener` do
nothing but call `Signal.emit()` on this QObject's own private signals
(`_hold_started_raw` etc.) -- Qt's signal/slot machinery detects that the
connected slot lives on a different thread than the emitting call and
auto-queues delivery, so `_on_hold_started`/`_on_hold_ended`/`_on_cancelled`
below always run on the Qt main thread, safe to touch widgets/Recorder/
Engine state directly.

Guard rails (see class docstring on each for detail):
  - `_busy` ignores a new hold_started while a previous dictation is still
    being processed (recording -> transcribing -> pasting).
  - Recordings under `MIN_RECORDING_S` are discarded silently (accidental
    taps on the hotkey).
  - A recording that comes back bit-exact silent (see
    `recorder.is_silent()`) is treated as a likely missing-Microphone-
    permission case and shown as an error rather than sent to the engine
    for an expensive, useless transcription.
  - Any transcription failure shows a brief error state in the indicator
    and logs -- this controller never lets an exception escape into Qt's
    event loop and crash the app.

STATUS: the controller is the single source of truth for "what is Saghi
doing right now", so the recording bar (ui/recording_bar.py) and the menu-bar
icon (ui/tray.py) can never disagree. `_recompute_status()` derives one of
disabled / recording / processing / error / loading / ready from three
inputs -- the dictation toggle, the pill's own state (`state_changed`) and
the engine status bridge -- and emits `status_changed(state, message)` only
when it actually changes. While idle (ready / loading / disabled) it also
tells the pill which idle face to show. Settings flow both ways: the
pill mode / position / glass settings are pushed into the pill, and a drag
or the pill's own "hide when idle" menu item is written back to settings.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Optional

import numpy as np
import soundfile as sf
from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal

from .. import history, livetype, mic_key, openrouter, paste, paste_probe, paths, system_mute
from .. import recorder as recorder_module
from ..cleanup import finish_dictation
from ..hotkey import HotkeyListener
from ..hotkey_spec import FN_COMBO, MIC_COMBO, active_hotkey, listener_combo
from ..recorder import Recorder, is_builtin_name, is_silent
from ..settings import VALID_PILL_MODES, SettingsManager
from . import sounds, strings
from .engine_status import EngineStatusBridge
from .recording_bar import RecordingBar

logger = logging.getLogger("saghi.ui.dictation")

# Recordings shorter than this are treated as an accidental tap on the
# hotkey and discarded silently -- no indicator error, no transcription,
# nothing saved. Per the task spec ("~0.4s").
MIN_RECORDING_S = 0.4

# Opening a mic normally takes ~0.1s, but an iPhone Continuity mic can take
# 1-10s and then send silence (measured on a real M5: "Audio Hardware Not
# Running"). Done on the UI thread, that froze the whole app -- the pill
# stuck mid-count with a flat wave. The open runs on a helper thread; the UI
# waits at most this long, then shows the recording pill and finishes the
# start when the mic answers (see _on_hold_started / _on_mic_opened).
MIC_OPEN_WAIT_S = 0.25
# A mic that has not answered after this long is stuck (a wedged audio
# driver): stop waiting, free the hotkey, and show a red "restart" error
# instead of a green light that does nothing.
MIC_OPEN_GIVE_UP_S = 6.0

# How long quitting waits for the Mac's sound to come back.
MUTE_SHUTDOWN_S = 1.0

# Tap-to-toggle: a hotkey press released within this time is a "tap" and keeps
# recording (latched) until the hotkey is pressed again; longer is a hold.
TAP_MAX_S = 0.35

# Quick text: the second press must begin this soon after the first one began.
DOUBLE_TAP_S = 0.6
# ... and the text is pasted this long after its release, so the keys are up.
QUICK_TEXT_DELAY_MS = 60

# Statuses that describe the pill's resting face rather than an active flow.
_IDLE_STATUSES = ("ready", "loading", "disabled")

# "Nothing applied to the pill yet" -- distinct from a real anchor of None
# (= default position), so the first settings pass always applies.
_UNSET = object()


class _TranscribeWorker(QThread):
    """
    Runs exactly one `engine.transcribe_array()` call on a background
    thread -- mirrors `filejob_page.py`'s `FileJobWorker` in shape and
    intent (never block the UI thread on inference). `cleanup_level` is
    applied inside `transcribe_array()` itself (see engine.py), so the
    returned `TranscribeResult.text` is already the cleaned transcript.

    Phase 6: if `openrouter_enabled`, an `openrouter.rephrase()` call runs
    right here too, on this same background thread -- straight after
    transcription, still before `finished_ok` is emitted -- rather than
    adding a second worker/thread hop for it. Per README_AR.md's explicit
    promise ("إذا تعذرت إعادة الصياغة، يلصق صاغي النص المحلي بدل فقدانه"),
    `openrouter.rephrase()` never raises for an expected failure mode: on
    success, `result.text` is replaced with the rephrased text in place; on
    ANY failure (missing key, no model, network/timeout, bad response), the
    already-cleaned local `result.text` is left untouched and the failure is
    only logged -- never surfaced as a blocking error. `result.raw_text`
    (the pre-cleanup ASR text) is never touched either way. `TranscribeResult`
    itself is unmodified (still just engine.py's dataclass) so every other
    caller (filejobs.py, api.py) is unaffected by this change.
    """

    finished_ok = Signal(object)  # engine.TranscribeResult
    failed = Signal(str)

    def __init__(
        self,
        engine,
        audio: np.ndarray,
        language: str,
        cleanup_level: str,
        openrouter_enabled: bool = False,
        openrouter_model: str = "",
        openrouter_instructions: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._audio = audio
        self._language = language
        self._cleanup_level = cleanup_level
        self._openrouter_enabled = openrouter_enabled
        self._openrouter_model = openrouter_model
        self._openrouter_instructions = openrouter_instructions

    def run(self) -> None:  # noqa: N802 -- QThread override
        t0 = time.monotonic()
        try:
            result = self._engine.transcribe_array(
                self._audio, 16000, language=self._language, cleanup_level=self._cleanup_level
            )

            if self._openrouter_enabled:
                rephrase_result = openrouter.rephrase(
                    result.text, self._openrouter_model, self._openrouter_instructions
                )
                if rephrase_result.ok:
                    result.text = rephrase_result.text
                else:
                    logger.warning(
                        "OpenRouter rephrase failed (%s) -- pasting/saving the local transcript instead",
                        rephrase_result.error,
                    )

            logger.info("Transcription done in %.1fs: %d characters", time.monotonic() - t0, len(result.text or ""))
            if not (result.text or "").strip():
                logger.warning("Model returned EMPTY text for %.2fs of audio", len(self._audio) / 16000.0)
            self.finished_ok.emit(result)
        except Exception as exc:  # noqa: BLE001 -- surface to the UI instead of crashing the app
            logger.exception("Dictation transcription failed")
            self.failed.emit(str(exc))


class DictationController(QObject):
    # Internal signals -- emitted from the hotkey listener thread, marshaled
    # to the Qt main thread by Qt's own queued-connection machinery. See
    # module docstring.
    _hold_started_raw = Signal()
    _hold_ended_raw = Signal()
    _cancelled_raw = Signal()
    _escape_raw = Signal()
    # (token, error or None) from the mic-open helper thread, see MIC_OPEN_WAIT_S.
    _mic_open_done = Signal(object, object)
    # A settings change made off the main thread, hopped onto it.
    _settings_raw = Signal(object)
    # (result or None, outcome) once live typing has corrected its text (livetype.py).
    _live_finished = Signal(object, str)

    # (state, message): state is one of disabled / recording / processing /
    # error / loading / ready; message is only non-empty for "error".
    status_changed = Signal(str, str)
    # The pill was clicked (or its menu's "open" item chosen).
    open_app_requested = Signal()

    def __init__(
        self,
        engine,
        engine_status: EngineStatusBridge,
        settings_manager: SettingsManager,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._engine_status = engine_status
        self._settings_manager = settings_manager

        self.recorder = Recorder()
        self.indicator = RecordingBar()
        self._hotkey = HotkeyListener(
            combo=listener_combo(settings_manager.current),
            on_hold_started=self._hold_started_raw.emit,
            on_hold_ended=self._hold_ended_raw.emit,
            on_cancelled=self._cancelled_raw.emit,
            on_escape=self._escape_raw.emit,
        )
        self._hold_started_raw.connect(self._on_hold_started)
        self._hold_ended_raw.connect(self._on_hold_ended)
        # Queued also when the listener is stopped or paused from the main
        # thread, so it never overtakes a "started" still waiting in the queue.
        self._cancelled_raw.connect(self._on_cancelled, Qt.ConnectionType.QueuedConnection)
        self._escape_raw.connect(self._on_cancelled)  # Esc = discard, held or latched
        self._mic_open_done.connect(self._on_mic_opened)
        self._live_finished.connect(self._on_live_finished)
        engine_status.status_changed.connect(self._on_engine_status_changed)

        self._enabled = True
        # True from a successfully-started recording until the whole flow
        # (recording -> processing -> paste/save/history -> hide) settles,
        # whichever branch it takes (including error/cancel exits). Guards
        # against overlapping dictations, see module docstring.
        self._busy = False
        self._recording_active = False
        self._pending_audio: Optional[np.ndarray] = None
        # Live typing of the current recording; None whenever the switch is off.
        self._live: Optional[livetype.LiveSession] = None
        self._worker: Optional[_TranscribeWorker] = None
        self._stopped = False
        # Slow mic open in progress (see MIC_OPEN_WAIT_S): the token of the
        # open we are waiting for, and what the user did meanwhile.
        self._open_token: Optional[object] = None
        # Token of a mic open we gave up on (MIC_OPEN_GIVE_UP_S); while set
        # the status stays "error" so the light is red, not green.
        self._stuck_token: Optional[object] = None
        self._end_requested = False
        self._cancel_requested = False
        # Tap-to-toggle state: when the current press began, whether the
        # recording is latched (kept going after a tap), and whether the next
        # release belongs to the press that just stopped a latched recording.
        self._press_time = 0.0
        self._latched = False
        self._ignore_release = False
        # Quick text: when the last short tap began (0 = none), and whether
        # the text is waiting for the second tap's release.
        self._tap_began = 0.0
        self._quick_text_pending = False

        # Optional features: what is applied now, so a settings change only
        # touches what changed, and with a switch off nothing is called.
        self._fn_applied = False
        self._mic_key_applied = False
        self._bar_applied = False
        # SystemMute is built on first use only; _muting = the current
        # recording asked it to mute and has not ended yet.
        self._mute: Optional[system_mute.SystemMute] = None
        self._muting = False
        self._mute_token: Optional[object] = None  # which recording's time limit is running
        self._stop_done = False
        self._settings_raw.connect(self._on_settings_changed, Qt.ConnectionType.QueuedConnection)

        # Single status source (see module docstring, STATUS). "" until the
        # first _recompute_status() below, so that pass always publishes.
        self._status = ""
        self._status_message = ""
        # Text of the error the pill is currently showing. Remembered here
        # (every show_error goes through _show_error) instead of read back
        # from the pill, so it is right the moment state_changed fires.
        self._error_message = ""
        # What was last pushed into the pill, so a settings change only
        # touches what changed (and never fights a drag in progress).
        self._pill_mode: object = _UNSET
        self._pill_anchor: object = _UNSET
        self._pill_glass: object = _UNSET

        self.indicator.state_changed.connect(self._on_indicator_state_changed)
        self.indicator.anchor_moved.connect(self._on_pill_anchor_moved)
        self.indicator.mode_change_requested.connect(self._on_pill_mode_requested)
        self.indicator.open_requested.connect(self._on_pill_open_requested)
        self.indicator.cancel_clicked.connect(self._on_cancel_clicked)
        self.indicator.confirm_clicked.connect(self._on_confirm_clicked)

        self._apply_pill_settings(settings_manager.current)
        self._apply_features(settings_manager.current)
        self._recompute_status()

        settings_manager.on_change(self._on_settings_changed)

    def _on_pill_open_requested(self) -> None:
        # Opening Saghi activates it, so never mid-dictation: the paste must
        # still land in the app the user is typing in.
        if self._status in ("ready", "loading", "disabled", "error"):
            self.open_app_requested.emit()

    # ---- lifecycle ----------------------------------------------------------

    def start(self) -> None:
        """Start the global hotkey listener and show the idle pill. Call once, at app startup."""
        if not self._mic_key_applied:
            mic_key.disable()  # left behind by a crash; nothing to do without its marker
        if self._enabled:
            self._hotkey.start()
        # Configured in __init__; hiding is what puts the pill at rest, which
        # in "always" mode is the compact resting pill.
        self.indicator.hide_indicator()

    def stop(self) -> None:
        """Stop the hotkey listener and tear down any in-flight recording. Call at app quit."""
        if self._stopped and self._stop_done:
            return
        self._stop_done = False
        self._stopped = True
        self._hotkey.stop()
        self._sync_mic_key()
        self._cancel_requested = True  # a slow mic open still pending closes itself
        self._latched = False
        self._drop_live()
        if self._recording_active:
            self._recording_active = False
            try:
                self.recorder.cancel()
            finally:
                self._end_recording_sound(None)
        if self._mute is not None:
            self._mute.shutdown(MUTE_SHUTDOWN_S)
        worker = self._worker
        if worker is not None:
            # A transcription still running must not paste, write history or
            # bring the pill back after the user chose Quit.
            for signal in (worker.finished_ok, worker.failed):
                try:
                    signal.disconnect()
                except (RuntimeError, TypeError):
                    pass
            # Its result is discarded anyway: give it a moment, then end it.
            # Waiting longer would freeze Quit for as long as inference (or a
            # cold model load) takes, and letting the QThread object die
            # while it still runs aborts the process at exit.
            if not worker.wait(300):
                worker.terminate()
                worker.wait(2000)
        self.indicator.hide_indicator()
        # hide_indicator() leaves the resting pill up in "always" mode; on
        # the way out nothing may stay on screen.
        self.indicator.hide()
        self._busy = False
        self._stop_done = True

    def restore_sound_now(self) -> None:
        """Last resort before a forced exit; safe to call from any thread."""
        if self._mute is not None:
            self._mute.shutdown(0.3)

    def suspend_hotkey(self) -> None:
        """The settings page is recording a new shortcut: the hotkey must not start a dictation."""
        self._hotkey.set_paused(True)

    def resume_hotkey(self) -> None:
        self._hotkey.set_paused(False)

    def set_enabled(self, enabled: bool) -> None:
        """Tray menu toggle (strings.TRAY_DICTATION_TOGGLE, checkable, default on)."""
        self._enabled = enabled
        self._sync_mic_key()
        if enabled:
            self._hotkey.start()
        else:
            self._hotkey.stop()
            self._latched = False
            if self._recording_active:
                self._drop_live()
            if self._open_token is not None:
                self._cancel_requested = True
                self.indicator.hide_indicator()
            if self._recording_active:
                self._recording_active = False
                try:
                    self.recorder.cancel()
                finally:
                    self._end_recording_sound(None)
                self.indicator.hide_indicator()
                self._busy = False
        self._recompute_status()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def status(self) -> str:
        """disabled / recording / processing / error / loading / ready."""
        return self._status

    @property
    def status_message(self) -> str:
        """The error text while status == "error", otherwise ""."""
        return self._status_message

    # ---- status ---------------------------------------------------------------

    def _compute_status(self) -> tuple[str, str]:
        # A running flow (pill state) outranks everything; then the toggle;
        # then the engine. `not engine.is_loaded` keeps the "loading" face
        # from lingering for up to a poll interval after a dictation has
        # just loaded the model (the status bridge only polls once a second).
        pill_state = self.indicator.state
        if pill_state == "recording":
            return "recording", ""
        if pill_state == "processing":
            return "processing", ""
        if pill_state == "error":
            return "error", self._error_message
        if self._stuck_token is not None:
            return "error", strings.INDICATOR_ERROR_MIC_STUCK
        if not self._enabled:
            return "disabled", ""
        if self._engine_status.state == "loading" and not self._engine.is_loaded:
            return "loading", ""
        return "ready", ""

    def _recompute_status(self) -> None:
        state, message = self._compute_status()
        if (state, message) == (self._status, self._status_message):
            return
        self._status = state
        self._status_message = message
        if state in _IDLE_STATUSES:
            self.indicator.set_idle_status(state)
        self.status_changed.emit(state, message)

    def _on_indicator_state_changed(self, _state: str) -> None:
        self._recompute_status()

    def _show_error(self, message: str, hide_ms: int = 2500) -> None:
        self._error_message = message
        self.indicator.show_error(message, auto_hide_ms=hide_ms)
        # state_changed only fires when the state itself changes; a new
        # message while the pill is already in "error" still has to show.
        self._recompute_status()

    # ---- floating pill <-> settings ---------------------------------------------

    def _apply_pill_settings(self, settings) -> None:
        if settings.floating_pill_mode != self._pill_mode:
            self._pill_mode = settings.floating_pill_mode
            self.indicator.set_idle_mode(settings.floating_pill_mode)

        pos = tuple(settings.floating_pill_pos) if settings.floating_pill_pos else None
        if pos != self._pill_anchor:
            self._pill_anchor = pos
            self.indicator.set_anchor(pos)

        if settings.glass_effect != self._pill_glass:
            self._pill_glass = settings.glass_effect
            self.indicator.set_glass_enabled(settings.glass_effect)

    def _on_pill_anchor_moved(self, x: int, y: int) -> None:
        # The pill is already there: record it as applied first so the
        # settings write below doesn't move it again.
        self._pill_anchor = (x, y)
        self._settings_manager.update(floating_pill_pos=[x, y])

    def _on_pill_mode_requested(self, mode: str) -> None:
        if mode in VALID_PILL_MODES:
            self._settings_manager.update(floating_pill_mode=mode)

    # ---- settings reactivity --------------------------------------------------

    def _on_settings_changed(self, settings) -> None:
        if QThread.currentThread() is not self.thread():
            self._settings_raw.emit(settings)  # shortcuts and widgets: main thread only
            return
        combo = listener_combo(settings)
        if combo != self._hotkey.combo:
            self._hotkey.set_combo(combo)
            self._keep_recording_without_its_key()
        self._apply_pill_settings(settings)
        self._apply_features(settings)

    # ---- optional features ------------------------------------------------

    def _apply_features(self, settings) -> None:
        """Push the optional switches that changed. Each fails on its own: dictation carries on."""
        use_fn = active_hotkey(settings) == FN_COMBO
        if use_fn != self._fn_applied:
            try:
                self._hotkey.set_fn_enabled(use_fn)
                self._fn_applied = use_fn
                self._keep_recording_without_its_key()
            except Exception:  # noqa: BLE001
                logger.exception("Could not switch the Fn key")

        self._sync_mic_key()

        if settings.recording_bar != self._bar_applied:
            try:
                self.indicator.set_opens(settings.recording_bar)
                self._bar_applied = settings.recording_bar
            except Exception:  # noqa: BLE001
                logger.exception("Could not switch the recording bar")

        if self._muting and not settings.mute_while_dictating:
            self._end_recording_sound(None)  # switched off mid-recording: sound back now

    def _keep_recording_without_its_key(self) -> None:
        """The old key's release will never arrive now: a recording it was
        holding stays on until the new key, Esc or the bar."""
        if self._recording_active or self._open_token is not None:
            self._latched = True

    def _sync_mic_key(self) -> None:
        """Take the mic key from macOS only while it is the dictation key and Saghi listens."""
        want = self._enabled and not self._stopped and active_hotkey(self._settings_manager.current) == MIC_COMBO
        if want == self._mic_key_applied:
            return
        try:
            if want:
                self._mic_key_applied = mic_key.enable()
            else:
                mic_key.disable()
                self._mic_key_applied = False
        except Exception:  # noqa: BLE001
            logger.exception("Could not switch the mic key")

    def _mute_instance(self) -> system_mute.SystemMute:
        if self._mute is None:
            self._mute = system_mute.SystemMute()
        return self._mute

    def recover_muted_audio(self) -> None:
        """At start-up: undo a mute a crash left behind. Nothing to do without the marker file."""
        try:
            if (paths.data_dir() / system_mute.MARKER_NAME).exists():
                self._mute_instance().recover()
        except Exception:  # noqa: BLE001
            logger.exception("Could not restore the Mac's sound")

    def _begin_recording_mute(self, tone) -> None:
        try:
            self._mute_instance().begin(tone)
            self._muting = True
            # The recorder keeps nothing past its cap, so a forgotten latched
            # recording must not keep the Mac muted past it.
            token = self._mute_token = object()
            QTimer.singleShot(int(recorder_module.MAX_DURATION_S * 1000), lambda: self._on_mute_cap(token))
        except Exception:  # noqa: BLE001
            logger.exception("Could not mute other audio")

    def _on_mute_cap(self, token) -> None:
        if self._muting and token is self._mute_token:
            logger.info("Recording reached its length limit: putting the sound back")
            self._end_recording_sound(None)

    def _end_recording_sound(self, tone: Optional[str]) -> None:
        """
        Every way a recording ends comes through here: put the sound back if
        this recording muted it, then play `tone` (None: no tone). Without a
        mute the tone plays at once, as ever.
        """
        then = (lambda: sounds.play(tone)) if tone else None
        if self._muting:
            self._muting = False
            try:
                self._mute.end(then)
                return
            except Exception:  # noqa: BLE001
                logger.exception("Could not restore the Mac's sound")
        if then is not None:
            then()

    # ---- the bar's buttons ---------------------------------------------

    def _on_cancel_clicked(self) -> None:
        if self._open_token is not None and not self._latched:
            self._ignore_release = True  # still held: its release must not latch
        self._on_cancelled()

    def _on_confirm_clicked(self) -> None:
        if self._open_token is None and not self._recording_active:
            return
        if self._open_token is not None and (self._cancel_requested or self._end_requested):
            return
        if not self._latched:
            self._ignore_release = True  # still held: its release must do nothing
        self._latched = False
        if self._open_token is not None:
            self._end_requested = True  # the mic is still opening
        else:
            self._stop_and_transcribe()

    # ---- engine status reactivity -----------------------------------------

    def _on_engine_status_changed(self, state: str, device: str, stack_path: str) -> None:
        # Once the model finishes loading mid-flow, swap the indicator's
        # "جارٍ تحميل النموذج…" text for the normal "جارٍ المعالجة…" one --
        # only meaningful while we're actually in the processing state for
        # THIS controller's own flow.
        if state == "ready" and self.indicator.state == "processing":
            self.indicator.show_processing(strings.INDICATOR_PROCESSING)
        self._recompute_status()

    # ---- hotkey-driven flow (main-thread slots, see module docstring) ------

    # ---- quick text (two quick taps) -----------------------------------------

    def _is_double_tap(self) -> bool:
        settings = self._settings_manager.current
        began, self._tap_began = self._tap_began, 0.0
        return (
            settings.quick_text_enabled
            and bool(settings.quick_text.strip())
            and began > 0
            and time.monotonic() - began <= DOUBLE_TAP_S
        )

    def _start_quick_text(self) -> None:
        """The second tap went down: drop the recording the first one began, paste on release."""
        self._quick_text_pending = True
        self._ignore_release = True
        self._latched = False
        if self._open_token is not None:
            self._cancel_requested = True  # _on_mic_opened drops it and frees the key
        elif self._recording_active:
            self._recording_active = False
            self._drop_live()  # too soon for it to have typed anything
            try:
                self.recorder.cancel()
            finally:
                self._end_recording_sound(None)
                self._busy = False
        self.indicator.hide_indicator()

    def _paste_quick_text(self) -> None:
        if self._stopped:
            return
        settings = self._settings_manager.current
        logger.info("Double tap: pasting the quick text (%d characters)", len(settings.quick_text))
        paste.paste_text(settings.quick_text, autopaste=settings.autopaste)

    def _on_hold_started(self) -> None:
        if self._is_double_tap():
            self._start_quick_text()
            return
        if self._latched:
            # Second press of a tap-to-toggle recording: stop and transcribe.
            # Its release belongs to this press and is ignored.
            self._latched = False
            self._ignore_release = True
            if self._open_token is not None:
                self._end_requested = True  # the mic is still opening
            else:
                self._stop_and_transcribe()
            return
        if self._busy:
            logger.debug("hold_started ignored -- a dictation is already in progress")
            return
        if self._stuck_token is not None:
            # The last open never answered and still holds the audio driver:
            # a second open would hang too (and could leave a stream live).
            logger.info("hold_started ignored -- the microphone is still stuck")
            self._show_error(strings.INDICATOR_ERROR_MIC_STUCK, hide_ms=6000)
            return
        self._busy = True
        self._press_time = time.monotonic()
        self._latched = False
        self._ignore_release = False

        settings = self._settings_manager.current
        token = object()
        done = threading.Event()
        outcome: dict = {}
        recorder = self.recorder

        def _open() -> None:
            t0 = time.monotonic()
            try:
                recorder.start(device=settings.microphone)
            except Exception as exc:  # noqa: BLE001 -- reported to the UI thread
                outcome["error"] = exc
            outcome["seconds"] = time.monotonic() - t0
            done.set()
            # Only read when the UI stopped waiting (the token check drops it otherwise).
            self._mic_open_done.emit(token, outcome.get("error"))

        self._open_token = token
        self._end_requested = False
        self._cancel_requested = False
        threading.Thread(target=_open, name="saghi-mic-open", daemon=True).start()

        if done.wait(MIC_OPEN_WAIT_S):
            self._open_token = None  # handled here; ignore the queued signal
            self._finish_start(outcome.get("error"))
            return

        # Slow mic: keep the UI alive. The pill counts from the press with a
        # flat wave (nothing captured yet) until the mic answers.
        logger.info("Microphone %r is slow to open -- waiting for it off the UI thread", settings.microphone or "default")
        self.indicator.set_style(settings.waveform_style)
        self.indicator.set_color(settings.waveform_color)
        self.indicator.show_recording(self.recorder.level)
        QTimer.singleShot(int(MIC_OPEN_GIVE_UP_S * 1000), lambda: self._on_mic_open_timeout(token))

    def _on_mic_open_timeout(self, token) -> None:
        if token is not self._open_token or self._stopped:
            return  # the mic answered (or the hold ended) in time
        name = self._settings_manager.current.microphone or "default"
        logger.error("Microphone %r did not open within %.0fs -- gave up (restart Saghi to recover)", name, MIC_OPEN_GIVE_UP_S)
        self._open_token = None
        self._stuck_token = token
        self._latched = False
        self._ignore_release = False
        self._busy = False
        if self._settings_manager.current.sound_feedback:
            sounds.play(sounds.ERROR)
        self._show_error(strings.INDICATOR_ERROR_MIC_STUCK, hide_ms=6000)

    def _on_mic_opened(self, token, error) -> None:
        if self._stuck_token is not None and token is self._stuck_token:
            # The stuck mic finally answered: drop what it opened, clear the red light.
            self._stuck_token = None
            if error is None:
                self.recorder.cancel()
            logger.info("Microphone answered after Saghi gave up on it -- discarded, status cleared")
            self._recompute_status()
            return
        if token is not self._open_token:
            return
        self._open_token = None
        if self._cancel_requested or self._stopped:
            if error is None:
                self.recorder.cancel()
            logger.info("Microphone opened after the hold was cancelled -- discarded")
            if not self._stopped:
                self.indicator.hide_indicator()
            self._latched = False
            self._busy = False
            return
        if self._end_requested:
            # Released before the mic answered: whatever it captured is not
            # the user's speech. Say which mic, instead of a silent nothing.
            if error is None:
                self.recorder.cancel()
            name = getattr(self.recorder, "device_name", None) or self._settings_manager.current.microphone
            logger.warning("Hotkey released before microphone %r finished opening", name or "default")
            self._show_error(strings.mic_silent_text(name) if name and not is_builtin_name(name) else strings.INDICATOR_ERROR_MIC)
            self._latched = False
            self._busy = False
            return
        self._finish_start(error)

    def _finish_start(self, error) -> None:
        settings = self._settings_manager.current
        if error is not None:
            logger.warning("Could not start recording: %s", error)
            if settings.sound_feedback:
                sounds.play(sounds.ERROR)
            self.indicator.set_color(settings.waveform_color)
            self._show_error(strings.INDICATOR_ERROR_MIC)
            self._latched = False
            self._busy = False
            return

        self._recording_active = True
        tone = sounds.play(sounds.START) if settings.sound_feedback else None
        if settings.mute_while_dictating:
            self._begin_recording_mute(tone)
        logger.info("Hold started: recording")
        if self.indicator.state != "recording":  # a slow open already shows it, counting from the press
            self.indicator.set_style(settings.waveform_style)
            self.indicator.set_color(settings.waveform_color)
            self.indicator.show_recording(self.recorder.level)
        if settings.live_typing and settings.autopaste:
            self._start_live(settings)

    # ---- live typing (settings.live_typing, see livetype.py) ----------------

    def _start_live(self, settings) -> None:
        engine, language, level = self._engine, settings.language, settings.cleanup_level

        def transcribe(audio: np.ndarray) -> str:
            return engine.transcribe_array(audio, 16000, language=language, cleanup_level=level).text or ""

        self._live = livetype.LiveSession(self.recorder, transcribe)
        self._live.start()

    def _drop_live(self) -> None:
        """Stop typing and leave the field as it is."""
        if self._live is not None:
            self._live.stop()
            self._live = None

    def _finish_live(self, final_text: str, result) -> None:
        """Correct the typed text on a helper thread; _on_live_finished gets the outcome."""
        live, self._live = self._live, None
        threading.Thread(
            target=lambda: self._live_finished.emit(result, live.finish(final_text)),
            name="saghi-live-finish", daemon=True,
        ).start()

    def _on_live_finished(self, result, outcome: str) -> None:
        if self._stopped:
            return
        if result is None:  # cancelled, or nothing was said
            self._pending_audio = None
            if self.indicator.state == "processing":
                self.indicator.hide_indicator()
            self._busy = False
            return
        if outcome == livetype.UNUSED:
            self._paste_final(finish_dictation(result.text))
        self._save_result(result)
        if outcome == livetype.DETACHED:
            self._show_error(strings.INDICATOR_LIVE_DETACHED, hide_ms=4000)

    def _on_hold_ended(self) -> None:
        if self._ignore_release:
            self._ignore_release = False
            if self._quick_text_pending:
                self._quick_text_pending = False
                QTimer.singleShot(QUICK_TEXT_DELAY_MS, self._paste_quick_text)
            return
        if not self._latched and (self._open_token is not None or self._recording_active):
            held_s = time.monotonic() - self._press_time
            if held_s < TAP_MAX_S:
                self._tap_began = self._press_time
            if self._settings_manager.current.tap_to_toggle and held_s < TAP_MAX_S:
                self._latched = True  # a tap: keep recording until the next press
                logger.info("Tap detected (%.2fs): recording stays on until the next press", held_s)
                return
        if self._open_token is not None:
            self._end_requested = True
            return
        if not self._recording_active:
            return
        self._stop_and_transcribe()

    def _stop_and_transcribe(self) -> None:
        if not self._recording_active:
            return
        self._recording_active = False
        self._latched = False
        if self._live is not None:
            self._live.stop()

        try:
            audio = self.recorder.stop()
        except BaseException:
            self._drop_live()
            self._end_recording_sound(None)
            raise
        duration_s = (len(audio) / 16000.0) if audio.size else 0.0
        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        logger.info("Hold ended: %.2fs of audio captured, peak level %.5f", duration_s, peak)

        if duration_s < MIN_RECORDING_S:
            logger.debug(
                "Discarding recording shorter than %.1fs (accidental tap, %.2fs captured)",
                MIN_RECORDING_S, duration_s,
            )
            self._end_recording_sound(None)
            self._drop_live()
            self.indicator.hide_indicator()
            self._busy = False
            return

        if is_silent(audio):
            self._end_recording_sound(None)
            self._drop_live()
            # Bit-exact silence. From the Mac's own mic it is a missing
            # Microphone permission. From another mic chosen in Settings it
            # is that device (a muted headset): name it and go back to the
            # built-in mic so the next try works.
            device_name = getattr(self.recorder, "device_name", None)
            if device_name and not is_builtin_name(device_name):
                logger.warning(
                    "Recording captured (%.2fs) but the chosen microphone %r sent bit-exact silence -- back to the built-in mic",
                    duration_s, device_name,
                )
                self._settings_manager.update(microphone=None)
                self._show_error(strings.mic_silent_text(device_name))
            else:
                logger.warning(
                    "Recording captured (%.2fs) but is bit-exact silence on the built-in mic -- "
                    "the Microphone permission is missing for Saghi (see recorder.is_silent())",
                    duration_s,
                )
                self._show_error(strings.INDICATOR_ERROR_MIC_PERMISSION, hide_ms=8000)
            self._busy = False
            return

        settings = self._settings_manager.current
        self._pending_audio = audio
        self._end_recording_sound(sounds.STOP if settings.sound_feedback else None)

        if not self._engine.is_loaded:
            self._engine_status.mark_loading()
            self.indicator.show_processing(strings.INDICATOR_LOADING_MODEL)
        else:
            self.indicator.show_processing(strings.INDICATOR_PROCESSING)

        logger.info("Transcribing %.2fs (engine loaded: %s, language: %s)", duration_s, self._engine.is_loaded, settings.language)
        self._worker = _TranscribeWorker(
            self._engine,
            audio,
            settings.language,
            settings.cleanup_level,
            openrouter_enabled=settings.openrouter_enabled,
            openrouter_model=settings.openrouter_model,
            openrouter_instructions=settings.openrouter_instructions,
            parent=self,
        )
        self._worker.finished_ok.connect(self._on_transcribe_finished)
        self._worker.failed.connect(self._on_transcribe_failed)
        self._worker.finished.connect(self._on_worker_thread_finished)
        self._worker.start()

    def _on_cancelled(self) -> None:
        """Discard the recording (Esc, or another key pressed with the hotkey). Idempotent."""
        self._quick_text_pending = False
        self._tap_began = 0.0
        if self._open_token is not None:
            if self._cancel_requested:
                return
            self._cancel_requested = True
            self._latched = False
            self._discarded_feedback()
            return
        if not self._recording_active:
            return
        self._recording_active = False
        self._latched = False
        try:
            self.recorder.cancel()
        except BaseException:
            self._drop_live()
            self._end_recording_sound(None)
            raise
        self._pending_audio = None
        self._discarded_feedback()
        if self._live is not None:
            self._finish_live("", None)  # takes back what it typed, then frees the hotkey
            return
        self._busy = False

    def _discarded_feedback(self) -> None:
        self.indicator.show_discarded()
        self._end_recording_sound(sounds.DISCARD if self._settings_manager.current.sound_feedback else None)

    # ---- transcription completion -------------------------------------------

    def _on_transcribe_finished(self, result) -> None:
        if self._stopped:
            return
        settings = self._settings_manager.current

        if not (result.text or "").strip():
            # Nothing left to paste (silence, or only a model hallucination
            # that cleanup removed). Pasting "" would wipe the user's
            # clipboard and send a stray Cmd+V, and history would get a
            # blank row, so just go back to idle.
            logger.info("Nothing to paste after cleanup (raw text: %r) -- skipped", (result.raw_text or "")[:80])
            if self._live is not None:
                self._finish_live("", None)
                return
            self._pending_audio = None
            self.indicator.hide_indicator()
            self._busy = False
            return

        final_text = finish_dictation(result.text)
        if self._live is not None:
            paste.set_clipboard(final_text)  # as always: the full text is never only in the field
            self._finish_live(final_text, result)
            return
        self._paste_final(final_text)
        self._save_result(result)

    def _paste_final(self, final_text: str) -> None:
        settings = self._settings_manager.current
        paste_result = paste.paste_text(final_text, autopaste=settings.autopaste)
        if settings.autopaste and not paste_result.pasted:
            logger.info(
                "Autopaste did not complete (likely a missing Accessibility permission grant) -- "
                "text is on the clipboard as the documented fallback"
            )
        elif settings.autopaste:
            paste_probe.probe(final_text)  # log-only trial, docs/PASTE_LEARNING.md step 0

    def _save_result(self, result) -> None:
        settings = self._settings_manager.current
        try:
            history.add_entry(
                source="dictation",
                language=result.language,
                cleanup_level=settings.cleanup_level,
                duration_s=result.duration_s,
                inference_s=result.inference_s,
                raw_text=result.raw_text,
                text=result.text,
            )
        except Exception:
            # Same policy as api.py/filejobs.py: a history-write failure
            # doesn't throw away a transcription that already succeeded.
            logger.exception("Failed to save dictation transcript to history")

        if settings.save_recordings and self._pending_audio is not None and self._pending_audio.size:
            self._save_recording(self._pending_audio)

        self._pending_audio = None
        self.indicator.hide_indicator()
        self._busy = False

    def _on_transcribe_failed(self, message: str) -> None:
        logger.error("Dictation transcription failed: %s", message)
        if self._stopped:
            return
        self._drop_live()
        if not self._engine.is_loaded:
            # The model never finished loading (missing/corrupt/out of
            # memory): drop the "loading" state, or the pill and menu-bar
            # icon would say "loading" forever.
            self._engine_status.mark_failed()
        if self._settings_manager.current.sound_feedback:
            sounds.play(sounds.ERROR)
        self._pending_audio = None
        self._show_error(strings.INDICATOR_ERROR_GENERIC)
        self._busy = False

    def _on_worker_thread_finished(self) -> None:
        # QThread housekeeping only -- UI state is already fully handled by
        # _on_transcribe_finished/_on_transcribe_failed, which always fire
        # before this (same pattern as filejob_page.py). The worker is a
        # child of this controller and holds the whole recording, so it is
        # deleted here, or every dictation would stay in memory until quit.
        worker = self.sender() or self._worker
        if worker is not None:
            worker.deleteLater()
        self._worker = None

    def _save_recording(self, audio: np.ndarray) -> None:
        try:
            paths.ensure_dirs()
            # Millisecond resolution, not just seconds: on a slow machine a
            # dictation takes 20-40s+ so second-resolution
            # filenames never collide, but on Apple Silicon
            # (near-realtime transcription) two short
            # back-to-back dictations could easily complete inside the same
            # second -- second-resolution names would silently overwrite
            # each other (sf.write has no "don't clobber" mode). Caught in
            # review, not by a test (this phase's test budget allows only
            # one recording per run, which can never collide with itself).
            now = time.time()
            ts = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + f"-{int((now % 1) * 1000):03d}"
            out_path = paths.recordings_dir() / f"{ts}.wav"
            sf.write(str(out_path), audio, 16000)
            logger.info("Saved dictation recording to %s", out_path)
        except Exception:
            logger.exception("Failed to save dictation recording")
