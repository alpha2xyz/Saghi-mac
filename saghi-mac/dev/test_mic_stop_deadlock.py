#!/usr/bin/env python3
"""
The microphone must be stopped from the audio thread, not from outside it.

Pa_StopStream on a running stream can deadlock inside macOS: the stopping
thread holds the AudioUnit lock and waits for the CoreAudio one, while the
audio thread holds the CoreAudio lock and, in PortAudio's startStopCallback,
waits for the AudioUnit one. The mic then stays stuck until Saghi restarts.
Recorder therefore makes its callback raise CallbackStop, waits for the
stream to finish by itself, and only then calls stop()/close().

The fake stream here has the same trap: stop() on a stream that has not
finished blocks forever. Checked:

  1. stop() returns quickly, closes the stream and keeps the last block.
  2. a stream whose callback went silent (device gone) falls back to a plain stop().
  3. a second recording is not affected by the first one's stop request.

Run from saghi-mac/:
    SAGHI_DATA_DIR=$(mktemp -d) PYTHONPATH=. python3 dev/test_mic_stop_deadlock.py

Real microphone (Mac only, records and discards; default 55 s):
    ... python3 dev/test_mic_stop_deadlock.py --real [seconds]
"""

from __future__ import annotations

import random
import sys
import threading
import time
import types
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402

from saghi import recorder as rec  # noqa: E402


def real_mic(seconds: float) -> None:
    end, cycles, worst = time.monotonic() + seconds, 0, 0.0
    while time.monotonic() < end:
        r = rec.Recorder()
        r.start()
        time.sleep(random.uniform(0.05, 0.35))
        t0 = time.monotonic()
        r.stop()
        worst = max(worst, time.monotonic() - t0)
        cycles += 1
        if rec._open_streams:
            print(f"FAIL the microphone got stuck after {cycles} recordings", flush=True)
            sys.exit(1)
    print(f"PASS {cycles} recordings, no stuck microphone (slowest stop {worst:.2f}s)")


if "--real" in sys.argv:
    rest = sys.argv[sys.argv.index("--real") + 1:]
    real_mic(float(rest[0]) if rest else 55.0)
    sys.exit(0)

_checks = 0


def check(cond: bool, label: str) -> None:
    global _checks
    _checks += 1
    print(("PASS " if cond else "FAIL ") + label, flush=True)
    if not cond:
        sys.exit(1)


BLOCK = 160
streams: list = []


class FakeSD(types.ModuleType):
    class CallbackStop(Exception):
        pass

    silent = False  # True: the device stops calling back after the first block

    def query_devices(self, device=None, kind=None):
        devices = [{"name": "MacBook Air Microphone", "max_input_channels": 1, "default_samplerate": 48000.0}]
        return devices if device is None else devices[device]

    def _terminate(self):
        pass

    def _initialize(self):
        pass


sd = FakeSD("sounddevice")


class InputStream:
    def __init__(self, samplerate, channels, dtype, device, callback, finished_callback=None):
        self._callback, self._finished = callback, finished_callback
        self.done = threading.Event()  # the audio thread has ended
        self.blocks = 0
        self.closed = False
        self.plain_stop = False
        streams.append(self)

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            self.blocks += 1
            try:
                self._callback(np.full((BLOCK, 1), 0.1, dtype=np.float32), BLOCK, None, None)
            except FakeSD.CallbackStop:
                break
            if sd.silent:
                return
            time.sleep(0.005)
        if self._finished is not None:
            self._finished()
        self.done.set()

    def stop(self):
        self.plain_stop = not self.done.is_set()
        if self.plain_stop and not sd.silent:
            threading.Event().wait()  # the deadlock

    def close(self):
        self.closed = True


sd.InputStream = InputStream
sys.modules["sounddevice"] = sd

# 1. a running stream
rec._open_streams = 0
r = rec.Recorder()
r.start()
time.sleep(0.05)
t0 = time.monotonic()
audio = r.stop()
elapsed = time.monotonic() - t0
check(elapsed < 0.5, f"stop() returns quickly ({elapsed:.2f}s)")
check(streams[0].closed and rec._open_streams == 0, "the stream is closed and no longer counted as open")
check(not streams[0].plain_stop, "stop() was only called after the audio thread had ended")
check(audio.size == streams[0].blocks * BLOCK, "every block is kept, the last one included")

# 2. the device went silent: no callback left to stop it from
sd.silent = True
r.start()
time.sleep(0.02)
t0 = time.monotonic()
audio = r.stop()
elapsed = time.monotonic() - t0
check(elapsed < rec.STOP_TIMEOUT_S, f"a silent device is stopped the plain way within the limit ({elapsed:.2f}s)")
check(streams[1].closed and rec._open_streams == 0, "and its stream is closed")
check(audio.size == BLOCK, "and what it captured is returned")
sd.silent = False

# 3. the next recording runs normally
r.start()
time.sleep(0.05)
check(streams[2].blocks > 3, "a new recording is not stopped by the previous request")
r.cancel()
check(streams[2].closed and rec._open_streams == 0, "cancel() closes the stream the same way")

print(f"\nALL PASSED ({_checks} checks)")
