#!/usr/bin/env python3
"""
system_mute.py: muting other audio while dictating must never leave the Mac
muted, never undo the user's own mute, and always call `then` exactly once.

The default run uses a fake audio backend and never touches a real device.
`--real` (macOS only) mutes and restores the real default output once.

Run from saghi-mac/:
    SAGHI_DATA_DIR=$(mktemp -d) PYTHONPATH=. python3 dev/test_system_mute.py [--real]
"""

from __future__ import annotations

import json
import logging
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from saghi import system_mute as sm  # noqa: E402

_checks = 0
_failed = 0


def check(cond: bool, label: str) -> None:
    global _checks, _failed
    _checks += 1
    _failed += not cond
    print(("PASS " if cond else "FAIL ") + label)


class Fake:
    """Devices by UID. `log` holds every write and every `then`, in order."""

    def __init__(self, **devices) -> None:
        self.muted = dict(devices) or {"speakers": False}
        self.ids = {uid: n + 10 for n, uid in enumerate(self.muted)}
        self.present = set(self.muted)
        self.default = next(iter(self.muted))
        self.settable = True
        self.set_works = True
        self.log: list = []
        self.block: dict = {}  # op name -> Event the call waits on
        self.entered: dict = {}  # op name -> Event set when the blocked call starts

    def hold(self, op: str) -> threading.Event:
        self.block[op] = threading.Event()
        self.entered[op] = threading.Event()
        return self.block[op]

    def _op(self, op: str) -> None:
        release = self.block.get(op)
        if release is not None:
            self.entered[op].set()
            release.wait(10)

    def _uid(self, device: int) -> str:
        return next(uid for uid, n in self.ids.items() if n == device)

    def default_output(self):
        return self.ids[self.default]

    def uid(self, device):
        return self._uid(device)

    def find(self, uid):
        return self.ids[uid] if uid in self.present else None

    def can_mute(self, device):
        return self.settable

    def get_mute(self, device):
        self._op("get")
        return self.muted[self._uid(device)]

    def set_mute(self, device, muted):
        self._op("mute" if muted else "unmute")
        uid = self._uid(device)
        self.log.append(("set", uid, muted))
        if self.set_works:
            self.muted[uid] = muted


class Tone:
    def __init__(self) -> None:
        self.done = False

    def poll(self):
        return 0 if self.done else None


def make(fake: Fake, marker: Path | None = None, **kwargs):
    marker = marker or Path(tempfile.mkdtemp()) / "marker.json"
    return sm.SystemMute(backend=fake, marker_path=marker, **kwargs), marker


def wait_for(cond, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while not cond():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.005)
    return True


def end_and_wait(mute: sm.SystemMute, fake: Fake, tag: str = "then") -> bool:
    done = threading.Event()

    def then() -> None:
        fake.log.append((tag, threading.current_thread().name))
        done.set()

    mute.end(then)
    return done.wait(3)


def thens(fake: Fake) -> int:
    return sum(1 for item in fake.log if item[0] == "then")


def sets(fake: Fake) -> list:
    return [item for item in fake.log if item[0] == "set"]


def fake_tests() -> None:
    # Expected warnings (stuck calls, corrupt marker) would look like failures.
    logging.getLogger("saghi.system_mute").setLevel(logging.CRITICAL + 1)
    reached: list = []

    def forbidden():
        reached.append(True)  # raising would be swallowed by the worker thread
        return None

    real_factory = sm._default_backend
    sm._default_backend = forbidden

    check("PySide6" not in sys.modules, "importing system_mute does not import Qt")

    # normal begin / end
    fake = Fake()
    mute, marker = make(fake)
    mute.begin()
    check(wait_for(lambda: fake.muted["speakers"]), "begin() mutes the default output")
    saved = json.loads(marker.read_text())
    check(saved == {"speakers": {"changed": "mute", "old": 0}}, "the marker holds the UID, the change and the old value")
    check(end_and_wait(mute, fake), "end() calls then")
    check(fake.log[-2:] == [("set", "speakers", False), ("then", "saghi-mute")], "restore happens before then, on the worker")
    check(not fake.muted["speakers"] and not marker.exists(), "device unmuted and marker removed")

    # end twice, end without begin
    check(end_and_wait(mute, fake) and thens(fake) == 2, "a second end() still calls then once")
    check(len(sets(fake)) == 2, "a second end() changes nothing")
    fake = Fake()
    mute, marker = make(fake)
    check(end_and_wait(mute, fake) and thens(fake) == 1 and not sets(fake), "end() without begin only calls then")
    mute.end()
    check(end_and_wait(mute, fake), "end() without a callback is fine")

    # the tone: mute waits for it
    fake = Fake()
    mute, _ = make(fake)
    tone = Tone()
    mute.begin(tone)
    time.sleep(0.1)
    check(not fake.muted["speakers"], "no mute while the start tone is still playing")
    tone.done = True
    check(wait_for(lambda: fake.muted["speakers"]), "mutes once the tone process ends")
    end_and_wait(mute, fake)

    # a tone that never ends: the cap
    fake = Fake()
    mute, _ = make(fake, tone_cap_s=0.2)
    t0 = time.monotonic()
    mute.begin(Tone())
    check(wait_for(lambda: fake.muted["speakers"]), "a tone that never ends is capped")
    check(0.15 < time.monotonic() - t0 < 1.0, f"cap respected ({time.monotonic() - t0:.2f}s)")
    end_and_wait(mute, fake)

    # end() before the delayed mute
    fake = Fake()
    mute, marker = make(fake)
    tone = Tone()
    mute.begin(tone)
    t0 = time.monotonic()
    check(end_and_wait(mute, fake), "end() during the tone calls then")
    check(time.monotonic() - t0 < 0.5, "end() does not wait for the tone")
    tone.done = True
    time.sleep(0.1)
    check(not sets(fake) and not marker.exists(), "end() before the delayed mute: never mutes")

    # end() while the mute call is running
    fake = Fake()
    mute, marker = make(fake)
    release = fake.hold("mute")
    mute.begin()
    check(fake.entered["mute"].wait(3), "mute call is in progress")
    done = threading.Event()
    mute.end(lambda: (fake.log.append(("then",)), done.set()))
    time.sleep(0.05)
    check(not done.is_set(), "then waits for the running mute and its restore")
    release.set()
    check(done.wait(3), "then runs after the mute call returns")
    check(fake.log == [("set", "speakers", True), ("set", "speakers", False), ("then",)], "mute, restore, then")
    check(not fake.muted["speakers"] and not marker.exists(), "not left muted")

    # end() while still asking CoreAudio, before the write
    fake = Fake()
    mute, marker = make(fake)
    release = fake.hold("get")
    mute.begin()
    fake.entered["get"].wait(3)
    done = threading.Event()
    mute.end(done.set)
    release.set()
    check(done.wait(3) and not sets(fake) and not marker.exists(), "end() before the write: nothing is changed")

    # rapid begin/end/begin/end
    fake = Fake()
    mute, marker = make(fake)
    count: list = []
    for _ in range(50):
        mute.begin()
        mute.end(lambda: count.append(1))
    check(end_and_wait(mute, fake), "50 rapid cycles drain")
    check(len(count) == 50, f"each then ran exactly once ({len(count)}/50)")
    check(not fake.muted["speakers"] and not marker.exists(), "not left muted after rapid cycles")
    mute.begin()
    mute.end()
    mute.begin()
    check(wait_for(lambda: fake.muted["speakers"]), "begin/end/begin ends muted (still recording)")
    mute.begin()
    end_and_wait(mute, fake)
    check(not fake.muted["speakers"] and not marker.exists(), "begin twice then end: restored")

    # the default output changes in between
    fake = Fake(speakers=False, headphones=False)
    mute, marker = make(fake)
    mute.begin()
    wait_for(lambda: fake.muted["speakers"])
    fake.default = "headphones"
    end_and_wait(mute, fake)
    check(not fake.muted["speakers"], "restores the device it muted, not the new default")
    check(all(item[1] == "speakers" for item in sets(fake)), "the new default is never touched")

    # user's own mute, user unmutes, no mute switch
    fake = Fake(speakers=True)
    mute, marker = make(fake)
    mute.begin()
    end_and_wait(mute, fake)
    check(fake.muted["speakers"] and not sets(fake) and not marker.exists(), "already muted by the user: left alone")
    fake = Fake()
    mute, marker = make(fake)
    mute.begin()
    wait_for(lambda: fake.muted["speakers"])
    fake.muted["speakers"] = False
    end_and_wait(mute, fake)
    check(len(sets(fake)) == 1 and not marker.exists(), "user unmuted meanwhile: left alone, marker cleared")
    fake = Fake()
    fake.settable = False
    mute, marker = make(fake)
    mute.begin()
    check(end_and_wait(mute, fake) and not sets(fake) and not marker.exists(), "no settable mute: skipped")

    # device unplugged, then back
    fake = Fake(headphones=False, speakers=False)
    mute, marker = make(fake)
    mute.begin()
    wait_for(lambda: fake.muted["headphones"])
    fake.present.discard("headphones")
    fake.default = "speakers"
    check(end_and_wait(mute, fake) and marker.exists(), "device gone: then still runs, marker kept")
    mute.begin()
    check(wait_for(lambda: fake.muted["speakers"]), "another device can still be muted meanwhile")
    check(set(json.loads(marker.read_text())) == {"headphones", "speakers"}, "both are remembered")
    end_and_wait(mute, fake)
    fake.present.add("headphones")
    mute.begin()
    end_and_wait(mute, fake)
    check(not any(fake.muted.values()) and not marker.exists(), "device back: restored on the next begin()")

    # restore that does not take
    fake = Fake()
    mute, marker = make(fake)
    mute.begin()
    wait_for(lambda: fake.muted["speakers"])
    fake.set_works = False
    end_and_wait(mute, fake)
    check(marker.exists(), "unconfirmed restore keeps the marker")
    fake.set_works = True
    mute.recover()
    check(wait_for(lambda: not marker.exists()) and not fake.muted["speakers"], "recover() retries it")

    # marker cannot be written
    fake = Fake()
    blocker = Path(tempfile.mkdtemp()) / "file"
    blocker.write_text("x")
    mute, _ = make(fake, blocker / "marker.json")
    mute.begin()
    end_and_wait(mute, fake)
    check(not sets(fake), "no marker, no mute")

    # crash recovery
    def crashed(fake: Fake) -> Path:
        marker = Path(tempfile.mkdtemp()) / "marker.json"
        marker.write_text(json.dumps({"speakers": {"changed": "mute", "old": 0}}))
        return marker

    fake = Fake(speakers=True)
    mute, marker = make(fake, crashed(fake))
    mute.recover()
    check(wait_for(lambda: not marker.exists()) and not fake.muted["speakers"], "recover: device present is unmuted")
    fake = Fake(speakers=True)
    fake.present.clear()
    mute, marker = make(fake, crashed(fake))
    mute.recover()
    end_and_wait(mute, fake)
    check(marker.exists() and not sets(fake), "recover: device absent keeps the marker")
    fake = Fake(speakers=False)
    mute, marker = make(fake, crashed(fake))
    mute.recover()
    check(wait_for(lambda: not marker.exists()) and not sets(fake), "recover: already unmuted is only cleared")
    for junk in ("{not json", "[1]", '{"speakers": 3}'):
        fake = Fake()
        mute, marker = make(fake)
        marker.write_text(junk)
        mute.begin()
        check(wait_for(lambda: fake.muted["speakers"]), f"a corrupt marker {junk!r} does not stop muting")
        end_and_wait(mute, fake)

    # stuck mute call that returns late
    fake = Fake()
    mute, marker = make(fake, call_timeout_s=0.2)
    release = fake.hold("mute")
    mute.begin()
    fake.entered["mute"].wait(3)
    t0 = time.monotonic()
    check(end_and_wait(mute, fake), "stuck mute: then still runs")
    check(time.monotonic() - t0 < 1.0 and mute.disabled, "within the time limit, and the feature is disabled")
    release.set()
    check(wait_for(lambda: len(sets(fake)) == 2 and not marker.exists()), "the late mute is followed by the restore")
    check(not fake.muted["speakers"], "not left muted")
    mute.begin()
    end_and_wait(mute, fake)
    check(len(sets(fake)) == 2, "disabled: no more muting")

    # stuck read before the write: must not mute late
    fake = Fake()
    mute, marker = make(fake, call_timeout_s=0.2)
    release = fake.hold("get")
    mute.begin()
    fake.entered["get"].wait(3)
    check(wait_for(lambda: mute.disabled), "a stuck read disables the feature")
    release.set()
    time.sleep(0.1)
    check(not sets(fake), "no late mute after giving up, even while still recording")

    # stuck restore
    fake = Fake()
    mute, marker = make(fake, call_timeout_s=0.2)
    mute.begin()
    wait_for(lambda: fake.muted["speakers"])
    release = fake.hold("unmute")
    check(end_and_wait(mute, fake) and mute.disabled, "stuck restore: then still runs")
    check(end_and_wait(mute, fake), "later end() does not wait for the stuck thread")
    check(marker.exists(), "marker kept while the restore is stuck")
    release.set()
    check(wait_for(lambda: not marker.exists()) and not fake.muted["speakers"], "restore completes when it unsticks")
    check(thens(fake) == 2, "each then exactly once")

    # a callback that raises
    fake = Fake()
    mute, _ = make(fake)

    def boom() -> None:
        raise RuntimeError("boom")

    mute.begin()
    mute.end(boom)
    check(end_and_wait(mute, fake), "a raising then does not kill the worker")

    # shutdown
    fake = Fake()
    mute, marker = make(fake)
    check(mute.shutdown(0.5) and not sets(fake), "shutdown() when never used returns at once")
    fake = Fake()
    mute, marker = make(fake)
    mute.begin()
    wait_for(lambda: fake.muted["speakers"])
    check(mute.shutdown(1.0), "shutdown() while muted finishes")
    check(not fake.muted["speakers"] and not marker.exists(), "and restores")
    mute.begin()
    check(end_and_wait(mute, fake) and len(sets(fake)) == 2, "after shutdown: no new mute, then still runs")
    fake = Fake()
    mute, marker = make(fake)
    mute.begin(Tone())
    check(mute.shutdown(1.0) and not sets(fake), "shutdown() during the tone never mutes")
    fake = Fake()
    mute, marker = make(fake)
    mute.begin()
    wait_for(lambda: fake.muted["speakers"])
    release = fake.hold("unmute")
    t0 = time.monotonic()
    check(mute.shutdown(0.3) is False and time.monotonic() - t0 < 0.8, "shutdown() while stuck returns in time")
    check(marker.exists(), "marker stays for the next start")
    release.set()

    # non-mac platform
    sm._default_backend = real_factory
    platform = sys.platform
    sys.platform = "linux"
    try:
        mute = sm.SystemMute(marker_path=Path(tempfile.mkdtemp()) / "marker.json")
        done = threading.Event()
        mute.begin()
        check(wait_for(lambda: mute._backend_tried), "off macOS: begin() asks for a backend")
        mute.end(done.set)
        check(done.wait(3) and sm._default_backend() is None, "off macOS: unavailable, then still runs")
    finally:
        sys.platform = platform
    check(not reached, "the default run never asked for the real backend")


def real_test() -> None:
    """Mute and restore the real default output once; the original state always comes back."""
    if sys.platform != "darwin":
        print("SKIP --real: macOS only")
        return
    audio = sm.CoreAudioBackend()
    device = audio.default_output()
    uid = audio.uid(device) if device else None
    check(bool(uid) and audio.find(uid) == device, "real: default output is found again by its UID")
    if not uid:
        return
    settable, original = audio.can_mute(device), audio.get_mute(device)
    print(f"real: before  settable={settable} muted={original}")
    if not settable or original:
        print("SKIP --real: no settable mute, or the user has it muted: not touching it")
        return
    marker = Path(tempfile.mkdtemp()) / "marker.json"
    mute = sm.SystemMute(marker_path=marker)
    t0 = time.monotonic()
    try:
        mute.begin()
        check(wait_for(lambda: audio.get_mute(device), 1.0), "real: begin() mutes")
        print(f"real: during  muted={audio.get_mute(device)} marker={marker.exists()}")
        done = threading.Event()
        mute.end(done.set)
        check(done.wait(3), "real: then called")
        print(f"real: after   muted={audio.get_mute(device)} marker={marker.exists()}")
        check(audio.get_mute(device) is original and not marker.exists(), "real: original state restored")
    finally:
        mute.shutdown(1.0)
        if audio.get_mute(device) != original:
            audio.set_mute(device, original)
        print(f"real: final   muted={audio.get_mute(device)} ({time.monotonic() - t0:.2f}s)")


if __name__ == "__main__":
    if "--real" in sys.argv:
        real_test()
    else:
        fake_tests()
    print(f"\n{'ALL PASSED' if not _failed else f'{_failed} FAILED'} ({_checks} checks)")
    sys.exit(1 if _failed else 0)
