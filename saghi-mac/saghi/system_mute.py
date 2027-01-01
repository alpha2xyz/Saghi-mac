"""
Silence the Mac's other audio while dictating, by muting the default output
device through CoreAudio (ctypes, no extra dependency).

Public API (every call returns at once, except `shutdown`):

    mute = SystemMute()
    mute.begin(tone)   # mute once the start tone process has ended (cap 1 s)
    mute.end(then)     # restore, then call `then()` on the worker thread
    mute.recover()     # undo a mute left behind by a crash
    mute.shutdown(1.0) # restore and wait briefly, at app quit

Threads (both daemon, started on first use):
  - the worker runs the requests in order, waits for the tone and is the only
    caller of `then`;
  - the CoreAudio thread is the only one that touches the audio backend and the
    marker file. The worker waits for it with a time limit, so a stuck
    CoreAudio call never holds back `then`. It stays queued behind the stuck
    call, so a mute that finishes late is still undone.

The marker file (`data_dir()/system_mute.json`) maps a device UID to what was
changed on it. It is written before muting and cleared only once the device is
confirmed unmuted (or no longer muted), so it survives a crash or a device that
is unplugged.

No Qt. Does nothing on platforms other than macOS.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from . import paths

logger = logging.getLogger("saghi.system_mute")

MARKER_NAME = "system_mute.json"
TONE_CAP_S = 1.0
CALL_TIMEOUT_S = 2.0


def _fourcc(code: str) -> int:
    return int.from_bytes(code.encode("ascii"), "big")


class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


class CoreAudioBackend:
    """The few CoreAudio calls needed. Failures raise OSError."""

    _SYSTEM = 1  # kAudioObjectSystemObject
    _UTF8 = 0x08000100

    def __init__(self) -> None:
        ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        u32, i32, void = ctypes.c_uint32, ctypes.c_int32, ctypes.c_void_p
        address, size = ctypes.POINTER(_Address), ctypes.POINTER(u32)
        ca.AudioObjectHasProperty.argtypes = [u32, address]
        ca.AudioObjectHasProperty.restype = ctypes.c_bool
        ca.AudioObjectIsPropertySettable.argtypes = [u32, address, ctypes.POINTER(ctypes.c_ubyte)]
        ca.AudioObjectIsPropertySettable.restype = i32
        ca.AudioObjectGetPropertyDataSize.argtypes = [u32, address, u32, void, size]
        ca.AudioObjectGetPropertyDataSize.restype = i32
        ca.AudioObjectGetPropertyData.argtypes = [u32, address, u32, void, size, void]
        ca.AudioObjectGetPropertyData.restype = i32
        ca.AudioObjectSetPropertyData.argtypes = [u32, address, u32, void, u32, void]
        ca.AudioObjectSetPropertyData.restype = i32
        cf.CFStringGetCString.argtypes = [void, ctypes.c_char_p, ctypes.c_long, u32]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFRelease.argtypes = [void]
        cf.CFRelease.restype = None
        self._ca, self._cf = ca, cf

    @staticmethod
    def _address(selector: str, scope: str) -> _Address:
        return _Address(_fourcc(selector), _fourcc(scope), 0)

    @staticmethod
    def _check(status: int, what: str) -> None:
        if status != 0:
            raise OSError(f"CoreAudio {what} failed ({status})")

    def _get(self, obj: int, selector: str, scope: str, value) -> None:
        size = ctypes.c_uint32(ctypes.sizeof(value))
        address = self._address(selector, scope)
        status = self._ca.AudioObjectGetPropertyData(
            obj, ctypes.byref(address), 0, None, ctypes.byref(size), ctypes.byref(value)
        )
        self._check(status, f"get '{selector}'")

    def default_output(self) -> Optional[int]:
        device = ctypes.c_uint32()
        self._get(self._SYSTEM, "dOut", "glob", device)
        return device.value or None

    def uid(self, device: int) -> Optional[str]:
        ref = ctypes.c_void_p()
        self._get(device, "uid ", "glob", ref)
        if not ref.value:
            return None
        try:
            buffer = ctypes.create_string_buffer(1024)
            if not self._cf.CFStringGetCString(ref, buffer, len(buffer), self._UTF8):
                return None
            return buffer.value.decode("utf-8")
        finally:
            self._cf.CFRelease(ref)

    def find(self, uid: str) -> Optional[int]:
        """The device with this UID, or None if it is not connected."""
        address = self._address("dev#", "glob")
        size = ctypes.c_uint32()
        status = self._ca.AudioObjectGetPropertyDataSize(
            self._SYSTEM, ctypes.byref(address), 0, None, ctypes.byref(size)
        )
        self._check(status, "size of 'dev#'")
        devices = (ctypes.c_uint32 * (size.value // ctypes.sizeof(ctypes.c_uint32)))()
        status = self._ca.AudioObjectGetPropertyData(
            self._SYSTEM, ctypes.byref(address), 0, None, ctypes.byref(size), devices
        )
        self._check(status, "get 'dev#'")
        for device in devices[: size.value // ctypes.sizeof(ctypes.c_uint32)]:
            try:
                if self.uid(device) == uid:
                    return device
            except OSError:
                continue  # a device that vanished while listing
        return None

    def can_mute(self, device: int) -> bool:
        address = self._address("mute", "outp")
        if not self._ca.AudioObjectHasProperty(device, ctypes.byref(address)):
            return False
        settable = ctypes.c_ubyte()
        status = self._ca.AudioObjectIsPropertySettable(device, ctypes.byref(address), ctypes.byref(settable))
        return status == 0 and bool(settable.value)

    def get_mute(self, device: int) -> bool:
        value = ctypes.c_uint32()
        self._get(device, "mute", "outp", value)
        return bool(value.value)

    def set_mute(self, device: int, muted: bool) -> None:
        address = self._address("mute", "outp")
        value = ctypes.c_uint32(1 if muted else 0)
        status = self._ca.AudioObjectSetPropertyData(
            device, ctypes.byref(address), 0, None, ctypes.sizeof(value), ctypes.byref(value)
        )
        self._check(status, "set 'mute'")


def _default_backend() -> Optional[CoreAudioBackend]:
    return CoreAudioBackend() if sys.platform == "darwin" else None


class SystemMute:
    def __init__(
        self,
        backend=None,
        marker_path: Optional[Path] = None,
        tone_cap_s: float = TONE_CAP_S,
        call_timeout_s: float = CALL_TIMEOUT_S,
    ) -> None:
        self._backend = backend  # None: created on the CoreAudio thread on first use
        self._backend_tried = backend is not None
        self._marker_path = marker_path
        self._tone_cap_s = tone_cap_s
        self._call_timeout_s = call_timeout_s
        self._entries: Optional[dict] = None  # CoreAudio thread only
        self._lock = threading.Lock()
        self._session = 0  # bumped by every begin()
        self._live = 0  # the session that may still mute; 0 = none
        self._wake = threading.Event()  # cuts the live session's tone wait short
        self._jobs: Optional[queue.SimpleQueue] = None
        self._calls: Optional[queue.SimpleQueue] = None
        self._disabled = False
        self._closed = False

    @property
    def disabled(self) -> bool:
        """True once a CoreAudio call got stuck: no more muting until restart."""
        return self._disabled

    # -- public, never blocking (except shutdown) --------------------------

    def begin(self, tone=None) -> None:
        """Mute after `tone` (a Popen, or None for at once) has finished."""
        with self._lock:
            if self._closed:
                return
            self._wake.set()
            self._session += 1
            self._live = self._session
            self._wake = threading.Event()
            self._post_locked(lambda s=self._session, w=self._wake: self._do_begin(s, tone, w))

    def end(self, then: Optional[Callable[[], None]] = None) -> None:
        """Restore what begin() muted, then call `then()` exactly once on the worker thread."""
        with self._lock:
            self._live = 0
            self._wake.set()
            self._post_locked(lambda: self._do_end(then))

    def recover(self) -> None:
        """Restore anything the marker file says we left muted."""
        with self._lock:
            self._post_locked(lambda: self._run(self._restore_all))

    def shutdown(self, timeout_s: float = 1.0) -> bool:
        """Restore and wait at most `timeout_s`. False if it did not finish in time."""
        done = threading.Event()
        with self._lock:
            self._closed = True
            self._live = 0
            self._wake.set()
            if self._jobs is None:
                return True  # never used

            def job() -> None:
                self._run(self._restore_all)
                done.set()

            self._post_locked(job)
        finished = done.wait(timeout_s)
        if not finished:
            logger.warning("Audio restore did not finish within %.1fs; it will be retried at next start", timeout_s)
        return finished and not self._disabled

    # -- worker thread -----------------------------------------------------

    def _post_locked(self, job: Callable[[], None]) -> None:
        if self._jobs is None:
            self._jobs = self._start_thread("saghi-mute")
        self._jobs.put(job)

    @staticmethod
    def _start_thread(name: str) -> queue.SimpleQueue:
        items: queue.SimpleQueue = queue.SimpleQueue()

        def loop() -> None:
            while True:
                item = items.get()
                try:
                    item()
                except Exception:
                    logger.warning("Muting other audio failed", exc_info=True)

        threading.Thread(target=loop, name=name, daemon=True).start()
        return items

    def _do_begin(self, session: int, tone, wake: threading.Event) -> None:
        if tone is not None:
            deadline = time.monotonic() + self._tone_cap_s
            while not wake.is_set() and tone.poll() is None and time.monotonic() < deadline:
                wake.wait(0.02)
        if self._disabled:
            self._run(self._restore_all)
        elif self._live == session:
            self._run(lambda: self._mute(session))

    def _do_end(self, then: Optional[Callable[[], None]]) -> None:
        try:
            self._run(self._restore_all)
        finally:
            if then is not None:
                then()

    def _run(self, call: Callable[[], None]) -> None:
        """Run `call` on the CoreAudio thread, waiting at most the time limit."""
        if self._calls is None:
            self._calls = self._start_thread("saghi-coreaudio")
        done = threading.Event()

        def wrapped() -> None:
            try:
                call()
            finally:
                done.set()

        self._calls.put(wrapped)
        # Once stuck: queue it (never drop a restore) but do not wait for it.
        if not self._disabled and not done.wait(self._call_timeout_s):
            self._disabled = True
            logger.error(
                "A CoreAudio call took over %.1fs: muting other audio is off until restart", self._call_timeout_s
            )

    # -- CoreAudio thread --------------------------------------------------

    def _audio(self):
        if not self._backend_tried:
            self._backend_tried = True
            self._backend = _default_backend()
        return self._backend

    def _mute(self, session: int) -> None:
        audio = self._audio()
        if audio is None:
            return
        self._restore_all()  # an earlier device that could not be restored yet
        device = audio.default_output()
        if device is None:
            return
        uid = audio.uid(device)
        if not uid or uid in self._load():
            return  # no way to find it again, or already muted by us
        if not audio.can_mute(device):
            logger.info("The output device has no mute switch: other audio is left as it is")
            return
        if audio.get_mute(device):
            return  # the user's own mute: nothing to undo later
        if self._live != session or self._disabled:
            return  # the recording ended while we were asking
        entries = self._load()
        entries[uid] = {"changed": "mute", "old": 0}
        if not self._save():
            del entries[uid]
            return  # no marker, no mute
        try:
            audio.set_mute(device, True)
        finally:
            if not audio.get_mute(device):
                del entries[uid]
                self._save()

    def _restore_all(self) -> None:
        entries = self._load()
        if not entries:
            return
        audio = self._audio()
        if audio is None:
            return
        for uid in list(entries):
            try:
                device = audio.find(uid)
                if device is None:
                    continue  # unplugged: keep the entry for later
                if audio.get_mute(device):
                    audio.set_mute(device, False)
                    if audio.get_mute(device):
                        logger.warning("The output device is still muted; will try again")
                        continue
                del entries[uid]
                self._save()
            except Exception:
                logger.warning("Could not restore the output device; will try again", exc_info=True)

    # -- marker file (CoreAudio thread) ------------------------------------

    def _path(self) -> Path:
        return self._marker_path or paths.data_dir() / MARKER_NAME

    def _load(self) -> dict:
        if self._entries is None:
            self._entries = {}
            try:
                data = json.loads(self._path().read_text(encoding="utf-8"))
                self._entries = {
                    uid: entry for uid, entry in data.items() if isinstance(entry, dict) and entry.get("changed") == "mute"
                }
            except FileNotFoundError:
                pass
            except (OSError, ValueError, AttributeError):
                logger.warning("Ignoring an unreadable mute marker", exc_info=True)
        return self._entries

    def _save(self) -> bool:
        path = self._path()
        try:
            if not self._entries:
                path.unlink(missing_ok=True)
                return True
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(self._entries, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
            return True
        except OSError:
            logger.warning("Could not write the mute marker", exc_info=True)
            return False
